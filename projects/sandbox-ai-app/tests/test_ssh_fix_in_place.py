"""A host's SSH failure has its fix where it is said, on every page (dead-end audit r2 A3, A6, S7; the user: "Wir
wollen immer direkt aus der App eine Lösung haben!"): a status line that shows it has the fix's button beside it
(widgets.NoticeLabel -> ssh_offer.FixButton; one mechanism instead of a page of its own for each), the folder chooser
of a host and the Files page ask the fix's question in place of "ssh-add in a terminal, then open this again" and
connect again. A changed host key is trusted only after the yes in ssh_offer's question, in sandbox-ai's own
known_hosts - the user's is never written; the chooser reads both, as sandbox-ai's own ssh does."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, remote, remote_chooser as RC, ssh_offer, widgets  # noqa: E402
from test_remote_chooser import Sai as HostsSai, failing, host  # noqa: E402,F401


class Sai:
    def secrets_unlock(self, *_):
        return 0, "", ""

    def host_key_review(self, name):
        return {}

    def remote_hosts(self):
        return ["ct1", "lab"]


class Page(QWidget):
    def __init__(self, on="lab"):
        super().__init__()
        self.sai, self.on, self.read = Sai(), on, []
        layout = QVBoxLayout(self)
        self.status = widgets.plain_label(log="test")
        layout.addWidget(self.status)

    def host(self):
        return self.on

    def refresh(self):
        self.read.append(1)


@pytest.fixture
def offers(monkeypatch):
    asked = []
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai, host, problem, then=None:
                        asked.append((host, problem, then)))
    monkeypatch.setattr(ssh_offer, "FIXED_AT", {})
    monkeypatch.setattr(backend, "SSH_SAID", {})
    return asked


@pytest.mark.parametrize("said, host, problem, words", [
    ("Cannot list the kits: the SSH host key of ct1 changed (it is not the one known for it)", "ct1",
     "host-key-changed", "Trust the new key…"),
    ("ct1: no answer (ct1 refused the SSH key (Permission denied (publickey)): it is not in ~/.ssh/authorized_keys "
     "there, or its passphrase is not in the ssh-agent)", "ct1", "key-refused", "Fix the SSH login to ct1…"),
    ("sandbox-ai is not installed on ct1 (bash: sandbox-ai: command not found)", "ct1", "not-installed",
     "Install sandbox-ai on ct1"),
    ("me@lab.example: Permission denied (publickey,password).", "lab", "key-refused", "Fix the SSH login to lab…"),
])
def test_a_status_line_with_a_hosts_ssh_failure_has_its_fix_beside_it(qapp, offers, said, host, problem, words):
    page = Page()
    page.status.setText(said)
    button = page.status.__dict__.get("ssh_fix")
    assert button is not None and not button.isHidden() and button.text() == words
    assert page.layout().indexOf(button) == page.layout().indexOf(page.status) + 1
    button.click()
    assert [(h, p) for h, p, _then in offers] == [(host, problem)]
    offers[0][2]()
    assert page.read == [1], "then the page reads again"
    page.status.setText("3 kits")
    assert button.isHidden()


def test_a_line_without_such_a_failure_gets_no_button(qapp, offers):
    page = Page()
    page.status.setText("lab: no answer (Connection timed out)")
    assert page.status.__dict__.get("ssh_fix") is None and page.status.__dict__.get("update_offer") is None


def test_the_changed_key_sentence_of_the_apps_own_ssh_is_recognised(qapp, offers):
    """remote.diagnose's words (translated, the target named, not the host's name): noted, and found for the host of
    sandbox-ai's list that is reached at that target."""
    target = remote.Target.parse("alice@lab.example")
    changed = remote.diagnose("@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@", target)
    refused = remote.diagnose("alice@lab.example: Permission denied (publickey).", target)
    assert isinstance(changed, remote.HostKeyChanged) and isinstance(refused, remote.AuthenticationNeeded)
    assert ssh_offer.problem_of(f"Not connected. {changed}") == ("alice@lab.example", "host-key-changed")
    assert ssh_offer.problem_of(str(refused)) == ("alice@lab.example", "key-refused")
    sai = HostsSai()
    assert ssh_offer.named(sai, "alice@lab.example") == "lab" and ssh_offer.named(sai, "lab") == "lab"
    assert ssh_offer.named(sai, "mallory@elsewhere.example") is None


class ChooserSai(HostsSai):
    def host_key_review(self, name):
        return {}

    def secrets_unlock(self, *_):
        return 0, "", ""


def chooser(qapp, wait):
    dialog = RC.RemoteChooser(None, ChooserSai(), "lab", "Folder")
    assert wait(lambda: not dialog.busy, 20)
    return dialog


@pytest.mark.parametrize("stderr, problem", [
    ("alice@lab.example: Permission denied (publickey).", "key-refused"),
    ("@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @", "host-key-changed"),
])
def test_the_folder_chooser_asks_the_fix_in_place_and_connects_again(host, tmp_path, monkeypatch, wait, qapp,  # noqa: F811
                                                                     offers, stderr, problem):
    fake = RC.SSH
    monkeypatch.setattr(RC, "SSH", failing(stderr, "", tmp_path)[0])
    widgets.SHOWN.clear()
    dialog = chooser(qapp, wait)
    assert wait(lambda: offers, 20), dialog.status.text()
    assert [(h, p) for h, p, _t in offers] == [("lab", problem)]
    assert not any(title == "Host key changed" for title, _text, _d in widgets.SHOWN), "no box with OK"
    assert "ssh-add" not in dialog.status.text() and "open this again" not in dialog.status.text()
    beside = dialog.status.__dict__.get("ssh_fix")
    assert beside is not None and not beside.isHidden(), "the question closed: its button stays beside the line"
    monkeypatch.setattr(RC, "SSH", fake)  # (fixed: the host lets us in)
    ssh_offer.FIXED_AT[("lab", problem)] = ssh_offer.time.monotonic()
    offers[0][2]()
    assert wait(lambda: dialog.list.count() > 0, 20), dialog.status.text()
    dialog.reject()


def test_a_fix_that_did_not_help_is_said_and_not_asked_in_a_loop(host, tmp_path, monkeypatch, wait, qapp, offers):  # noqa: F811
    monkeypatch.setattr(RC, "SSH", failing("alice@lab.example: Permission denied (publickey).", "", tmp_path)[0])
    ssh_offer.FIXED_AT[("lab", "key-refused")] = ssh_offer.time.monotonic()
    dialog = chooser(qapp, wait)
    assert wait(lambda: "did not let you in" in dialog.status.text(), 20)
    assert not offers
    dialog.reject()


def test_the_chooser_reads_sandbox_ais_own_known_hosts_too_and_writes_neither(tmp_path):
    class WithHosts:
        def module(self, name):
            assert name == "hosts"
            return type("Hosts", (), {"known_hosts_file": staticmethod(lambda: tmp_path / "own known")})
    known = RC.known_files(WithHosts())
    assert known == f'"{tmp_path / "own known"}" "~/.ssh/known_hosts" "/etc/ssh/ssh_known_hosts"'
    assert RC.known_files(HostsSai()) is None, "a stand-in without the module: ssh's own files"
