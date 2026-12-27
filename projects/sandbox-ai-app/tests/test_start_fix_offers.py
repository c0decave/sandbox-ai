"""Live audit 2026-12-25 against a Mac, R1 and R7: Start on a host whose key changed, that refused the key or has no
sandbox-ai ended as raw ssh text in the terminal tab ("...remove with: ssh-keygen -f ...", "exec: sandbox-ai: not
found") and "The start ended with an error (exit status 255): its terminal shows why."; a start on a host whose
secrets are locked said "sandbox-ai secrets unlock" (which unlocks this machine). The fix's question takes the
place of those lines - on the host the start ran on - and the start goes on after it. The same for every other
command a terminal tab runs on a host (resume, attach, shell, login): the window's in_terminal."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QWidget  # noqa: E402

from sandbox_ai_app import backend, session_start, ssh_offer, unlock_offer  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

CHANGED = ("@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@\r\n"
           "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @\r\n"
           "The fingerprint for the ED25519 key sent by the remote host is\nSHA256:0ZoEizekCeHiav3w1PInwnlZu0FSRCTFBikDpkVvZD8.\r\n"
           '  remove with:\r\n  ssh-keygen -f "/home/u/.config/sandbox-ai/known_hosts" -R "[127.0.0.1]:2223"\r\n'
           "Host key for [127.0.0.1]:2223 has changed and you have requested strict checking.\r\n"
           "Host key verification failed.\r\n\n[sandbox-ai: exit status 255; close the tab with ×]\n")
REFUSED = "user@127.0.0.1: Permission denied (publickey,password,keyboard-interactive).\r\n"
BARE = "/bin/sh: line 0: exec: sandbox-ai: not found\r\n"
LOCKED = ("agent-sandbox: Session failed to start: the secrets are locked (encrypted with the primary password): "
          "sandbox-ai secrets unlock\n\n[sandbox-ai: exit status 1; close the tab with ×]\n")


class Bar:
    def __init__(self):
        self.said = []

    def ask(self, text, choices, cancelled=None, level="warn"):
        self.said.append(text)

    def say(self, text, seconds=6, level="info"):
        self.said.append(text)


class Tab:
    def __init__(self, text):
        self.text, self.bar = text, Bar()

    def start_tail(self):
        return self.text


class Page(session_start.SessionStart, QWidget):
    def __init__(self, sai):
        super().__init__()
        self.sai, self.notices = sai, []

    def session_notice(self, text, role="secondary", status=False):
        self.notices.append(text)


@pytest.fixture
def offers(monkeypatch):
    made = []
    monkeypatch.setattr(ssh_offer, "FIXED_AT", {})
    monkeypatch.setattr(backend, "SSH_SAID", {})
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai, host, problem, then=None: made.append(
        ("ssh", host, problem, then)))
    monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai, host, then=None, note="": made.append(
        ("unlock", host, None, then)))
    return made


@pytest.mark.parametrize("status, text, problem", [(255, CHANGED, "host-key-changed"), (255, REFUSED, "key-refused"),
                                                   (127, BARE, "not-installed")])
def test_a_start_that_met_an_ssh_problem_offers_its_fix_then_starts(qapp, offers, status, text, problem):
    page, tab, again = Page(backend.SandboxAI()), Tab(text), []
    page.start_ended(status, tab, "mac", "claude", "s1", True, again.append)
    (kind, host, found, then), = offers
    assert (kind, host, found) == ("ssh", "mac", problem)
    said = " ".join(tab.bar.said + page.notices)
    assert "ssh-keygen" not in said and "its terminal shows why" not in said and "exec:" not in said, said
    assert "mac" in said
    then()
    assert again == ["s1"]


def test_a_start_on_a_host_with_locked_secrets_asks_that_hosts_password_then_starts(qapp, offers):
    page, tab, again = Page(backend.SandboxAI()), Tab(LOCKED), []
    page.start_ended(1, tab, "maclock", "claude", "s1", True, again.append)
    (kind, host, _, then), = offers
    assert (kind, host) == ("unlock", "maclock")
    assert "sandbox-ai secrets unlock" not in " ".join(tab.bar.said + page.notices)
    then()
    assert again == ["s1"]


def test_this_machines_start_and_other_failures_are_said_as_before(qapp, offers):
    page = Page(backend.SandboxAI())
    tab = Tab(REFUSED)  # (an agent's own ssh inside a sandbox of this machine: not the host's key)
    page.start_ended(255, tab, "local", "claude", None, True, lambda name: None)
    other = Tab("agent-sandbox: git push: Permission denied (publickey).\n")
    page.start_ended(1, other, "mac", "claude", None, True, lambda name: None)
    assert offers == []
    assert other.bar.said[-1].startswith("mac: Not started: ")


def test_a_fix_done_just_now_that_fails_again_is_said_not_asked_again(qapp, offers, monkeypatch):
    page = Page(backend.SandboxAI())
    monkeypatch.setattr(ssh_offer, "fixed_recently", lambda host, problem: True)
    tab = Tab(REFUSED)
    page.start_ended(255, tab, "mac", "claude", None, True, lambda name: None)
    assert offers == [] and tab.bar.said


def test_any_tab_of_a_hosts_command_offers_the_fix_and_runs_again(qapp, offers, monkeypatch):
    """Resume, attach, shell, login on a host: ssh_offer.tab_ended, called by the window for a tab that ended."""
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "host_entries", lambda: [
        {"name": "local", "kind": "local"}, {"name": "mac", "kind": "ssh", "ssh": "user@mac.example", "port": 2223}])
    argv = ["ssh", "-tt", "-o", "BatchMode=yes", "-p", "2223", "--", "user@mac.example", "exec sandbox-ai attach s1"]
    assert ssh_offer.host_of_argv(sai, argv) == "mac"
    assert ssh_offer.host_of_argv(sai, ["ssh", "-p", "22", "--", "user@mac.example", "x"]) is None, "another port"
    assert ssh_offer.host_of_argv(sai, ["/bin/sh", "-c", "x"]) is None
    runs = []
    assert ssh_offer.tab_ended(None, sai, argv, 255, CHANGED, lambda: runs.append(1)) is True
    (kind, host, problem, then), = offers
    assert (host, problem) == ("mac", "host-key-changed")
    then()
    assert runs == [1]
    assert ssh_offer.tab_ended(None, sai, argv, 0, CHANGED, lambda: None) is False
    assert ssh_offer.tab_ended(None, sai, argv, 1, REFUSED, lambda: None) is False, "the command's own failure"
    assert ssh_offer.tab_ended(None, sai, ["sandbox-ai", "attach"], 255, CHANGED, lambda: None) is False
