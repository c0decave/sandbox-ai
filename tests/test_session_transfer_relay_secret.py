"""A secret that only the source host of a relay keeps reaches the target (review 2 of the session copy/move,
2026-12-25: `session copy HOSTA:NAME HOSTB` named a command - "secrets send" - that could not work: this machine does
not keep the secret). `sandbox-ai secrets send NAME HOST --from SOURCE` joins two commands of this machine by a pipe:
`secrets relay NAME` on SOURCE writes the value to its standard output (never to a terminal), `secrets set NAME` on
HOST reads it - the value passes through the kernel's pipe, never through this process, a file, an argument or a log.
A locked store on SOURCE is unlocked there after one question on a terminal, then the send goes on."""
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_session_state import isolated, m, make_session, st  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("secret_store_relay_tests", ROOT / "sandbox/secret_store.py")
ss = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ss)
VALUE = "sk-relay-0123456789-never-shown"


@pytest.fixture(autouse=True)
def private(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")


class Stream(io.StringIO):
    def __init__(self, tty=False):
        super().__init__()
        self.tty = tty

    def isatty(self):
        return self.tty


def test_relay_writes_the_value_to_a_pipe_and_never_to_a_terminal(monkeypatch):
    ss.FileStore().set("API_KEY", VALUE, plain=True)
    piped, said, errors = Stream(), [], Stream()
    monkeypatch.setattr(sys, "stdout", piped)
    assert ss.main(["relay", "API_KEY"], out=said.append, err=errors) == 0
    assert piped.getvalue() == VALUE + "\n" and VALUE not in "".join(said) + errors.getvalue()
    terminal = Stream(tty=True)
    monkeypatch.setattr(sys, "stdout", terminal)
    assert ss.main(["relay", "API_KEY"], out=said.append, err=errors) == 1
    assert terminal.getvalue() == "" and "never shown on a terminal" in errors.getvalue()
    monkeypatch.setattr(sys, "stdout", Stream())
    assert ss.main(["relay", "NOPE"], out=said.append, err=errors) == 1 and "no secret NOPE" in errors.getvalue()


def test_relay_of_a_locked_store_ends_with_its_own_status(monkeypatch):
    def locked(name, ask=True):
        raise ss.Locked(ss.locked_text())
    monkeypatch.setattr(ss, "get", locked)
    out, errors = Stream(), Stream()
    monkeypatch.setattr(sys, "stdout", out)
    assert ss.main(["relay", "API_KEY"], err=errors) == ss.EXIT_LOCKED
    assert out.getvalue() == "" and "the secrets are locked" in errors.getvalue()


class Hosts:
    LOCAL = "local"

    def __init__(self, there=(), sender=(0, b""), receiver=(0, b"API_KEY kept (file, encrypted)\n")):
        self.there, self.receiver, self.started, self.ran = set(there), receiver, [], []
        self.sender = sender if isinstance(sender, list) else [sender]

    def load(self):
        return {"src": {}, "dst": {}}

    def argv(self, name, args, tty=False):
        return ["ssh", *(["-t"] if tty else []), name, "sandbox-ai", *args]

    def run(self, host, args, input=None, timeout=120):
        self.ran.append((host, list(args), input))
        if args == ["secrets", "list"]:
            return 0, "NAME  STORE\n" + "".join(f"{name}  file\n" for name in sorted(self.there)), ""
        return 0, "", ""

    def popen(self, argv, **kwargs):
        index = len(self.started)
        sending = "relay" in argv
        if sending:
            status, text = self.sender[min(len([a for a, _ in self.started if "relay" in a]), len(self.sender) - 1)]
        else:
            receivers = self.receiver if isinstance(self.receiver, list) else [self.receiver]
            status, text = receivers[min(len([a for a, _ in self.started if "set" in a]), len(receivers) - 1)]
        process = type("Process", (), {})()
        process.argv, process.kwargs, process.returncode, process.pid = argv, kwargs, status, 1000 + index
        process.stdout = io.BytesIO(b"<the pipe>" if sending else text)
        process.stderr = io.BytesIO(text if sending else b"")
        # (a receiver's refusal is on its standard error: its text when it failed)
        process.communicate = lambda timeout=None: (b"", b"") if sending else (text, b"") if status == 0 else (b"", text)
        process.wait = lambda timeout=None: status
        process.poll = lambda: status
        self.started.append((argv, process))
        return process


def test_send_from_joins_the_two_hosts_by_a_pipe_of_this_machine():
    hosts, said = Hosts(), []
    assert ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen) == 0
    (sender_argv, sender), (receiver_argv, receiver) = hosts.started
    assert sender_argv == ["ssh", "src", "sandbox-ai", "secrets", "relay", "API_KEY"]
    assert receiver_argv == ["ssh", "dst", "sandbox-ai", "secrets", "set", "API_KEY"]
    assert receiver.kwargs["stdin"] is sender.stdout, "the value goes from one command into the other: a pipe"
    assert sender.kwargs["stdin"] == subprocess.DEVNULL
    assert not [call for call in hosts.ran if call[2]], "nothing of it is this process's input to a command"
    assert "API_KEY sent from src to dst" in said[0] and "<the pipe>" not in "".join(said)


def test_send_from_asks_first_and_replaces_only_on_request():
    hosts, said, asked = Hosts(there={"API_KEY"}), [], []
    with pytest.raises(ValueError, match="dst keeps a secret API_KEY already"):
        ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen)
    hosts = Hosts()
    assert ss.send("API_KEY", "dst", said.append, hosts=hosts, source="src", popen=hosts.popen,
                   ask=lambda question: asked.append(question) or False) == 1
    assert hosts.started == [] and "from src to dst" in asked[0] and "whoever controls" in asked[0]
    with pytest.raises(ValueError, match="no host nowhere"):
        ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="nowhere", popen=hosts.popen)
    with pytest.raises(ValueError, match="is where the secret is"):
        ss.send("API_KEY", "src", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen)


def test_a_locked_source_is_unlocked_there_after_one_question_then_sent():
    locked = (ss.EXIT_LOCKED, b"sandbox-ai secrets: the secrets are locked (encrypted with the primary password): "
                              b"sandbox-ai secrets unlock\n")
    hosts, said, unlocked = Hosts(sender=[locked, (0, b"")]), [], []
    assert ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen,
                   terminal=True, call=lambda argv: unlocked.append(argv) or 0) == 0
    assert unlocked == [["ssh", "-t", "src", "sandbox-ai", "secrets", "unlock"]], "typed on this terminal, into src"
    assert len([argv for argv, _ in hosts.started if "relay" in argv]) == 2
    # nothing to ask on: said as the store says it, with the host - what the app's and the web's unlock offer reads
    hosts = Hosts(sender=[locked])
    with pytest.raises(ValueError, match="on src: the secrets are locked .*hosts run src -- secrets unlock"):
        ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen, terminal=False)


def test_the_fix_of_a_relayed_copy_sends_from_the_source_host(monkeypatch):
    hosts = m.hosts()
    fixes = hosts.secret_fixes("dst", [("API_KEY", "--secret-env", True), ("OTHER", "--secret-env", False)],
                               source="src")
    assert fixes[0]["commands"] == [["sandbox-ai", "secrets", "send", "API_KEY", "dst", "--from", "src", "--yes"]]
    assert "src's" in fixes[0]["title"]
    # (it runs on the terminal: a locked store at the source, no primary password at the target are asked and done
    # there by the send itself - piped, it could only fail with a command to type; seen live)
    assert fixes[0]["terminal"] is True and hosts.secret_fixes("dst", [("K", "--secret", True)])[0]["terminal"] is True
    assert fixes[1]["commands"] == [["sandbox-ai", "hosts", "run", "dst", "--", "secrets", "set", "OTHER"]]


def test_a_relay_looks_for_the_secret_on_the_source_host(tmp_path, st, monkeypatch):
    """`session copy src:work dst`: what dst lacks is compared with what src keeps (not this machine)."""
    hosts = m.hosts()
    monkeypatch.setattr(hosts, "load", lambda path=None: {"src": {}, "dst": {}})
    seen = {}

    def missing(name, args, here=None, there=None, via=None):
        seen.update(name=name, here=here)
        return [("API_KEY", "--secret-env KEY=API_KEY", "API_KEY" in (here or ()))]
    monkeypatch.setattr(hosts, "missing_secrets", missing)

    def run(where, args, input=None, timeout=120):
        if args == ["secrets", "list"]:
            return 0, "NAME  STORE\nAPI_KEY  file\n" if where == "src" else "NAME  STORE\n", ""
        return 1, "", ""
    assert m.secrets_lacking("dst", ["--secret-env", "KEY=API_KEY"], run, source="src") == [
        ("API_KEY", "--secret-env KEY=API_KEY", True)]
    assert seen == {"name": "dst", "here": {"API_KEY"}}
    lines = []
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: False)
    assert m.secrets_there(lines.append, "copy", "dst", [("API_KEY", "x", True)], False, source="src") is False
    assert any("src does: sandbox-ai secrets send API_KEY dst --from src" in line for line in lines), lines


def test_a_target_without_a_primary_password_gets_one_after_one_question_then_the_send_goes_on(monkeypatch):
    """Live, review 2: a relayed copy to a host that never kept a secret ended with "set one there first ... then
    send it again" - what `secrets send` of this machine's own secret asks and does right there."""
    refused = (ss.EXIT_NO_PASSWORD, b"sandbox-ai secrets: no primary password is set\n")
    hosts, said, asked = Hosts(receiver=[refused, (0, b"API_KEY kept (file, encrypted)\n")]), [], []
    monkeypatch.setattr(ss, "password_set_there", lambda host, ask=None, yes=False, terminal=None:
                        asked.append((host, yes, terminal)) or True)
    assert ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen,
                   terminal=True) == 0
    assert asked == [("dst", True, True)] and len([a for a, _ in hosts.started if "set" in a]) == 2
    assert "API_KEY sent from src to dst" in said[0]
    # declined, or nothing to ask on: said with the host it is missing on (what the app's and the web's offer read)
    hosts = Hosts(receiver=[refused])
    monkeypatch.setattr(ss, "password_set_there", lambda host, ask=None, yes=False, terminal=None: False)
    with pytest.raises(ss.NoPrimaryPassword, match="dst did not keep it: no primary password is set there"):
        ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen, terminal=False)


def test_a_fix_that_failed_says_why_before_it_names_what_is_lacking(monkeypatch):
    """Without a terminal (--fix: the web, a script) the reason was dropped: "bring the secrets there" and nothing of
    "no primary password is set there" - the words the web's own fix (set one on that host) is found by."""
    hosts, lines = m.hosts(), []

    def failed(host, message, fixes, **kwargs):
        raise ValueError("sandbox-ai secrets: dst did not keep it: no primary password is set there, and its private "
                         "files would hold the secret unencrypted")
    monkeypatch.setattr(hosts, "fix_there", failed)
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: False)
    assert m.secrets_there(lines.append, "copy", "dst", [("API_KEY", "--secret-env", True)], False, fix=True,
                           source="src") is False
    assert "dst did not keep it: no primary password is set there" in lines[0], lines
    assert any("secrets send API_KEY dst --from src" in line for line in lines[1:]), lines


def test_a_locked_store_at_the_target_is_unlocked_there_then_the_send_goes_on():
    """Live, review 2: both stores locked - the source's was unlocked after its question, the target's ended the send
    with "did not keep it: the secrets are locked: sandbox-ai secrets unlock" (a command for another machine)."""
    locked = (1, b"sandbox-ai secrets: the secrets are locked (encrypted with the primary password): sandbox-ai "
                 b"secrets unlock\n")
    hosts, said, unlocked = Hosts(receiver=[locked, (0, b"API_KEY kept (file, encrypted)\n")]), [], []
    assert ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen,
                   terminal=True, call=lambda argv: unlocked.append(argv) or 0) == 0
    assert unlocked == [["ssh", "-t", "dst", "sandbox-ai", "secrets", "unlock"]], "typed on this terminal, into dst"
    assert "API_KEY sent from src to dst" in said[0]
    # nothing to ask on: said with the host whose store it is, and that host's own unlock command
    hosts = Hosts(receiver=[locked])
    with pytest.raises(ValueError, match="on dst: the secrets are locked .*hosts run dst -- secrets unlock"):
        ss.send("API_KEY", "dst", said.append, yes=True, hosts=hosts, source="src", popen=hosts.popen, terminal=False)
