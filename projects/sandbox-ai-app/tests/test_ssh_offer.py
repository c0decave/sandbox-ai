"""A host's SSH failure is fixed right where it is met (ssh_offer; direct-fix audit 5 F4, F8-F10): an older host's
"unknown command" is HostTooOld (the update from here is offered on it), a changed host key is reviewed with both
fingerprints and trusted for that host only, a refused key is unlocked (ssh-add) or set up there with the password,
a host without sandbox-ai gets it installed - each asked once, then what failed runs again; what ssh said arrives
clean (no carriage returns, not cut mid-word, no command to copy)."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, ssh_offer, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

CHANGED = (
    "@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@\r\n"
    "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @\r\n"
    "@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@\r\n"
    "IT IS POSSIBLE THAT SOMEONE IS DOING SOMETHING NASTY!\r\n"
    "The fingerprint for the ED25519 key sent by the remote host is\n"
    "SHA256:0ZoEizekCeHiav3w1PInwnlZu0FSRCTFBikDpkVvZD8.\r\n"
    "Offending ED25519 key in /home/u/.config/sandbox-ai/known_hosts:1\r\n"
    '  ssh-keygen -f "/home/u/.config/sandbox-ai/known_hosts" -R "[127.0.0.1]:2222"\r\n'
    "Host key for [127.0.0.1]:2222 has changed and you have requested strict checking.\r\n"
    "Host key verification failed.\r\n")


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_SECRET", "pass word")
    monkeypatch.setattr(widgets, "SHOWN", [])

    def at_once(function, *args, done, **kw):
        try:
            result = function(*args)
        except Exception as exc:  # noqa: BLE001 - as the real one hands it on
            done(None, exc)
            return
        done(result, None)
    monkeypatch.setattr(widgets, "background", at_once)
    monkeypatch.setattr(ssh_offer, "FIXED_AT", {})
    monkeypatch.setattr(backend, "SSH_SAID", {})
    return tmp_path


def test_an_older_hosts_unknown_command_is_host_too_old(qapp, env, monkeypatch):
    """F4: `sandbox-ai: unknown command 'toolchain'` (a host before toolchains) is the update to do, as HostTooOld -
    never shown raw."""
    sai = backend.SandboxAI()
    old = (2, "", "sandbox-ai: unknown command 'toolchain'; see sandbox-ai --help\n")
    text = sai.too_old_text("ct1", old, ("toolchain", "list"))
    assert text and "unknown command" not in text and "ct1" in text
    assert isinstance(sai.too_old_error("ct1", (2, "", "sandbox-ai x: unknown option --live"), "x"), backend.HostTooOld)
    assert sai.too_old_text("local", old, "toolchain") is None, "this machine's own copy: not a host to update"
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120: old)
    with pytest.raises(backend.HostTooOld):
        sai.host_toolchains("ct1")
    with pytest.raises(backend.HostTooOld):
        sai.toolchains_of_run("claude-1", "ct1")


def test_what_ssh_said_arrives_clean_and_noted(qapp, env, monkeypatch):
    sai = backend.SandboxAI()
    if not callable(getattr(sai.module("hosts"), "ssh_failure", None)):
        pytest.skip("this sandbox-ai has no hosts.ssh_failure")
    status, _, err = sai.ssh_clean("mac", (255, "", CHANGED))
    assert status == 255 and "\r" not in err and "ssh-keygen" not in err and "SHA256:0ZoEize" in err
    assert len(err) < 400, "short enough that no caller's [-500:] cuts it"
    assert backend.ssh_said(f"Add toolchain: {err}") == ("mac", "host-key-changed")
    _, _, err = sai.ssh_clean("mac", (127, "", "/bin/sh: 1: exec: sandbox-ai: not found\n"))
    assert backend.ssh_said(err) == ("mac", "not-installed")
    assert sai.ssh_clean("mac", (255, "", "ssh: connect to host x: Connection refused\r\n"))[2] == \
        "ssh: connect to host x: Connection refused\n", "another failure: as it came, without carriage returns"
    assert sai.ssh_clean("local", (255, "", "a\r\n")) == (255, "", "a\r\n")


def test_problem_of_reads_noted_own_and_raw_words(qapp, env):
    backend.ssh_noted("ct1 kann nicht", "ct1", "key-refused")
    assert ssh_offer.problem_of("Fehler: ct1 kann nicht") == ("ct1", "key-refused"), "noted: in any language"
    assert ssh_offer.problem_of("sandbox-ai is not installed on ct2 (sh: x)") == ("ct2", "not-installed")
    assert ssh_offer.problem_of("the SSH host key of ct3 changed (it shows ...)") == ("ct3", "host-key-changed")
    assert ssh_offer.problem_of(CHANGED, ran_on="ct4") == ("ct4", "host-key-changed")
    assert ssh_offer.problem_of(CHANGED, ran_on="local") is None
    assert ssh_offer.problem_of("open failed: Permission denied", ran_on="ct4") is None, "a file's, not ssh's"


class FakeSai:
    def __init__(self, review=None, state=None, unlock_fails=0):
        self.calls, self.review, self.state, self.unlock_fails = [], review, state, unlock_fails

    def host_key_review(self, host):
        self.calls.append(("review", host))
        return self.review

    def host_key_trust(self, host, seen):
        self.calls.append(("trust", host, seen))
        return {"trusted": seen}

    def host_key_state(self, host):
        self.calls.append(("state", host))
        return self.state

    def host_key_unlock(self, key, passphrase):
        self.calls.append(("unlock", key, passphrase))
        if self.unlock_fails:
            self.unlock_fails -= 1
            raise ValueError("wrong passphrase")
        return True

    def host_key_install(self, host, password):
        self.calls.append(("install-key", host, password))
        return "/home/u/.ssh/id_ed25519"

    def host_install(self, host, **kw):
        self.calls.append(("install", host))
        return {"name": host, "error": None, "after": "0.2.87"}


REVIEW = {"name": "mac", "host": "[127.0.0.1]:2222", "known": False,
          "old": [{"type": "ED25519", "fingerprint": "SHA256:old", "file": "x", "line": 1, "mine": True}],
          "new": [{"type": "ED25519", "fingerprint": "SHA256:new"}]}


def test_a_changed_host_key_is_shown_with_both_keys_and_trusted_on_yes(qapp, env, monkeypatch):
    sai, again = FakeSai(review=REVIEW), []
    ssh_offer.offer(None, sai, "mac", "host-key-changed", then=lambda: again.append(1))
    title, text, _ = widgets.SHOWN[0]
    assert "mac" in title and "SHA256:old" in text and "SHA256:new" in text and "attack" in text
    assert "ssh-keygen" not in text and "authorized_keys" not in text
    assert sai.calls == [("review", "mac"), ("trust", "mac", ["SHA256:new"])] and again == [1]
    assert ssh_offer.fixed_recently("mac", "host-key-changed")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # Cancel: nothing trusted, nothing run again
    sai, again = FakeSai(review=REVIEW), []
    ssh_offer.offer(None, sai, "mac", "host-key-changed", then=lambda: again.append(1))
    assert sai.calls == [("review", "mac")] and again == []


def test_a_refused_key_is_unlocked_or_set_up_with_the_password(qapp, env):
    sai, again = FakeSai(state={"identity": "/k/id", "locked": True, "public": True}, unlock_fails=1), []
    ssh_offer.offer(None, sai, "mac", "key-refused", then=lambda: again.append(1))
    assert sai.calls == [("state", "mac"), ("unlock", "/k/id", "pass word"), ("unlock", "/k/id", "pass word")]
    assert again == [1] and "Wrong passphrase" in widgets.SHOWN[1][1], "a wrong one is said in the next question"
    assert all("pass word" not in str(shown) for shown in widgets.SHOWN), "never shown"
    sai, again = FakeSai(state={"identity": "/k/id", "locked": False, "public": True}), []
    ssh_offer.offer(None, sai, "mac", "key-refused", then=lambda: again.append(1))
    assert sai.calls == [("state", "mac"), ("install-key", "mac", "pass word")] and again == [1]


def test_a_host_without_sandbox_ai_gets_it_installed(qapp, env):
    sai, again = FakeSai(), []
    ssh_offer.offer(None, sai, "mac", "not-installed", then=lambda: again.append(1))
    assert "Install" in widgets.SHOWN[0][0] and sai.calls == [("install", "mac")] and again == [1]


def test_a_warning_with_such_a_failure_is_the_fix_instead(qapp, env, monkeypatch):
    """The hook of widgets.inform: the warning is not shown, the fix's question is (and THEN runs after it); a fix
    done just now that fails again is shown as the warning (no loop of questions)."""
    from sandbox_ai_app import unlock_offer
    sai, again = FakeSai(), []
    sai.remote_hosts = lambda: ["mac"]
    monkeypatch.setattr(unlock_offer, "default_sai", sai)
    assert not ssh_offer.at_once(None, "sandbox-ai is not installed on this (sh: x)"), "no host of the list"
    assert ssh_offer.at_once(None, "Add toolchain\nsandbox-ai is not installed on mac (sh: x)",
                             then=lambda: again.append(1))
    qapp.processEvents()
    assert sai.calls == [("install", "mac")] and again == [1]
    assert not ssh_offer.at_once(None, "sandbox-ai is not installed on mac (sh: x)"), "fixed just now: shown"
    assert not ssh_offer.at_once(None, "something else went wrong")


def test_hosts_test_offers_the_fix_and_tests_again(qapp, env, monkeypatch):
    import sandbox_ai_app.hosts_page as hp
    sai = backend.SandboxAI()
    if not sai.hosts_supported():
        pytest.skip("this sandbox-ai has no hosts.py")
    sai.host_add("mac", "user@192.0.2.20", 22, "", "")
    monkeypatch.setattr(hp, "background", widgets.background)
    answers = [{"name": "mac", "ssh": False, "error": "the SSH host key of mac changed: this can be an attack",
                "problem": "host-key-changed", "fixed": [], "warnings": []},
               {"name": "mac", "ssh": True, "version": "sandbox-ai 0.2.87", "doctor": [], "error": None,
                "fixed": [], "warnings": []}]
    monkeypatch.setattr(sai, "host_test", lambda name: answers.pop(0))
    trusted = []
    monkeypatch.setattr(sai, "host_key_review", lambda name: REVIEW)
    monkeypatch.setattr(sai, "host_key_trust", lambda name, seen: trusted.append((name, seen)))
    page = hp.HostsPage(sai, lambda argv, title: None)
    page.table.clearSelection()
    page.table.selectRow(widgets.find_row(page.table, "mac"))
    page.test()
    assert trusted == [("mac", ["SHA256:new"])] and answers == [], "trusted, then tested again"
    assert "0.2.87" in page.status.text()


def test_an_install_whose_sudo_asks_runs_in_a_tab_and_then_goes_on(qapp, env):
    """Live audit 2026-12-25, R13: the install in a terminal tab (sudo asks there) ended without continuing."""
    from PySide6.QtWidgets import QWidget

    class Window(QWidget):
        def __init__(self, status):
            super().__init__()
            self.status, self.tabs = status, []

        def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
            self.tabs.append((list(argv), title, embedded))
            ended(self.status)
            return True

    class Sudo(FakeSai):
        def host_install(self, host, **kw):
            return {"name": host, "error": "sudo wants a password", "needs_password": True}

        def host_install_terminal(self, host):
            return ["ssh", "-tt", host, "install"]
    again, window = [], Window(0)
    ssh_offer.install(window, Sudo(), "mac", lambda: again.append(1))
    assert window.tabs == [(["ssh", "-tt", "mac", "install"], "mac: install", True)] and again == [1]
    again, window = [], Window(3)
    ssh_offer.install(window, Sudo(), "mac", lambda: again.append(1))
    assert again == [] and widgets.SHOWN and "exit status 3" in widgets.SHOWN[-1][1]
