"""The fix of what a host's command said runs on THAT host, wherever its words are shown (dead-end audit r5 S1).

Before: a session of host h1 whose store was locked asked "Unlock secrets - this computer" and ran `secrets unlock`
on this machine - from the Sessions page (no host of its own: it lists every host's rows), from the dialogs opened
from a row and from the Operator window (their host a plain attribute) - and "Update sandbox-ai" there updated this
machine. Now the host travels with the command's result (ran.py: SandboxAI.call notes every failed command with the
host it ran on, widgets.background hands that to whatever handles the result, an exception carries it), and
unlock_offer.host_of reads a window's plain host too. Nothing here passes a host to inform/warn: the tests force it
for every kind of answer (locked, too old, "copy these lines") through the real SandboxAI.call."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialog, QFormLayout, QGridLayout, QHBoxLayout, QMainWindow, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, said_fix, unlock_offer, update_offer, widgets  # noqa: E402
from test_prompts_page import env  # noqa: E402,F401

LOCKED = "sandbox-ai: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock\n"
USAGE = ("usage: sandbox-ai [-h] [--version] COMMAND ...\nsandbox-ai: error: argument command: invalid choice: "
         "'{command}' (choose from 'claude', 'codex', 'list', 'hosts', 'images')\n")
BLOCK = ("sandbox-ai rules: the proxy of web1 is not there\nWhat fixes it (copy these lines), then run it again:\n"
         "  sudo modprobe tun\n")
OLD_HINT = "sandbox-ai: this needs a newer version: update it (sandbox-ai update)\n"  # (a sandbox-ai of itself)
ANSWERS = {"locked": (1, "", LOCKED), "too-old": (2, "", USAGE), "block": (1, "", BLOCK), "old-hint": (1, "", OLD_HINT)}


def where(args):
    """(host, the command's words) of what SandboxAI._call was asked."""
    if args[:2] == ("hosts", "run") and len(args) > 3:
        return args[2], tuple(args[4:] if args[3] == "--" else args[3:])
    return "local", tuple(args)


@pytest.fixture
def sai(env, monkeypatch):  # noqa: F811
    """A SandboxAI whose launcher is faked below call(): host h1 answers as sai.mode says (the real launcher's
    statuses), this machine answers well; sai.asked: (host, words) of every command."""
    one = backend.SandboxAI()
    one.asked, one.mode = [], "locked"
    monkeypatch.setattr(one, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "h1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])

    def fake(*args, timeout=120, input=None, argv=None, limit=None):
        host, words = where(args)
        one.asked.append((host, words))
        if host != "h1":
            if words[:2] == ("hosts", "update"):
                one.mode = "fine"
                return 0, '[{"name": "h1", "changed": true}]', ""
            return 0, "", ""
        if words[:2] == ("secrets", "unlock"):
            one.mode = "fine"
            return 0, "", ""
        if one.mode in ANSWERS:
            status, out, err = ANSWERS[one.mode]
            return status, out, err.format(command=words[0]) if one.mode == "too-old" else err
        return 0, "{}", ""
    monkeypatch.setattr(one, "_call", fake)
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
    monkeypatch.setattr(unlock_offer, "default_sai", one)
    return one


class Bot:
    """What came up: the password questions (title), the boxes (title, text, buttons); a box's fix is pressed."""

    def __init__(self, monkeypatch, qapp, press=True):
        self.passwords, self.boxes, self.terminal, self.qapp = [], [], [], qapp
        monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
        monkeypatch.setattr(widgets, "ask_password", lambda parent, title, text, accept=None, **kw:
                            self.passwords.append(title) or "pw")
        monkeypatch.setattr(widgets, "background", lambda function, *args, done=None, **kw: self.sync(function, args, done))
        bot = self

        class Box:
            def __init__(self, title, text):
                self.title, self.text, self.buttons = title, text, []

            def addButton(self, words, role):  # noqa: N802
                button = QtWidgets.QPushButton(words)
                self.buttons.append(button)
                return button

            def setEscapeButton(self, button):  # noqa: N802 - (OK is every message's escape button: inform sets it)
                self.escape = button

            def press(self):
                fix = next((b for b in self.buttons if b.objectName() in ("update_offer_button", "said_fix_button")),
                           None)
                if fix is not None:
                    fix.click()

        def box(parent, icon, title, text, details=None, error=None, warnings=()):
            made = Box(title, "\n".join(str(part) for part in (error, text, *warnings) if part))
            bot.boxes.append(made)
            return made
        monkeypatch.setattr(widgets, "_box", box)
        monkeypatch.setattr(widgets, "show_veiled", lambda made: made.press() if press else None)
        monkeypatch.setattr(widgets, "show_modeless", lambda made: made.press() if press else None)
        monkeypatch.setattr(widgets, "confirm", lambda *a, **k: True)

    def sync(self, function, args, done):
        """widgets.background without a thread, the result handled as the real one hands it on (ran.handling)."""
        from sandbox_ai_app import ran
        ran.begin()
        try:
            result, error = function(*args), None
        except Exception as exc:  # noqa: BLE001
            result, error = None, exc
        with ran.handling(ran.taken(error)):
            done(result, error)

    def settle(self):
        for _ in range(6):
            self.qapp.processEvents()


def unlocked(sai):
    return [host for host, words in sai.asked if words[:2] == ("secrets", "unlock")]


def updated(sai):
    return [words[2] for host, words in sai.asked if host == "local" and words[:2] == ("hosts", "update")]


class Terminal(QMainWindow):
    """A window with the app's terminal: what ran in it."""

    def __init__(self, sai):
        super().__init__()
        self.sai, self.ran = sai, []
        self.setCentralWidget(QWidget())

    def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
        self.ran.append(list(argv))
        return True


# -- the command's result carries its host ----------------------------------------------------------------------------

def test_a_failed_command_is_noted_with_the_host_it_ran_on(sai):
    from sandbox_ai_app import ran
    result = sai.host_run("h1", "rules", "reload", "web1", "--json")
    assert result[0] == 1 and ran.said_on(result) == "h1", "the result itself"
    assert ran.said_on("Not reloaded: " + result[2].strip()[-500:]) == "h1", "and its words, whoever shows them"
    assert ran.said_on("Nothing of that was said") is None
    assert sai.call("list").ran_on == "local" and ran.said_on("") is None


def test_an_exception_of_a_backend_call_carries_the_host(sai):
    from sandbox_ai_app import ran
    ran.begin()
    with pytest.raises(ValueError) as raised:
        sai.rules_reload("web1", "h1")
    ran.taken(raised.value)
    assert ran.said_on(raised.value) == "h1"


def test_the_same_words_of_two_hosts_go_to_the_one_whose_result_is_handled(sai, monkeypatch):
    from sandbox_ai_app import ran
    monkeypatch.setattr(sai, "_call", lambda *args, **kw: (1, "", LOCKED))
    ran.begin()
    sai.host_run("h1", "pause", "web1")
    mine = ran.taken()
    sai.host_run("local", "pause", "other")  # (the newest of these words is this machine's)
    with ran.handling(mine):
        assert ran.said_on("Not paused: " + LOCKED) == "h1"
    assert ran.said_on("h1: no answer (" + LOCKED.strip() + ")") == "h1", "several said it: the one the words name"


# -- a warning of a page that has no host of its own (Sessions: every host's rows) -------------------------------------

@pytest.fixture
def page(sai, qapp):
    one = Terminal(sai)
    one.show()
    yield one
    one.close()
    one.deleteLater()
    qapp.processEvents()


def test_a_locked_host_is_unlocked_there_and_the_action_runs_again(sai, page, qapp, monkeypatch):
    bot = Bot(monkeypatch, qapp)
    did = []

    def act():
        widgets.background(sai.rules_reload, "web1", "h1", done=lambda result, error: did.append(error) or (
            widgets.warn(page, "Reload the rules of web1 on h1", f"Not reloaded: {error}") if error else None))
    from sandbox_ai_app import again
    again.run(act)
    bot.settle()
    assert bot.passwords == ["Unlock secrets - h1"], "never this computer's"
    assert unlocked(sai) == ["h1"] and "local" not in unlocked(sai)
    assert len(did) == 2 and did[-1] is None, "then what failed, once more"


def test_a_too_old_host_is_updated_there(sai, page, qapp, monkeypatch):
    sai.mode = "old-hint"  # (the host's sandbox-ai names itself: "sandbox-ai update" - not this machine's update)
    bot = Bot(monkeypatch, qapp)
    widgets.background(sai.rules_reload, "web1", "h1", done=lambda result, error: widgets.warn(
        page, "Reload", f"Not reloaded: {error}"))
    bot.settle()
    assert [b.text() for b in bot.boxes[0].buttons][0] == "Update sandbox-ai on h1"
    assert updated(sai) == ["h1"]
    assert page.ran == [], "this machine's update did not start"


def test_a_hosts_usage_answer_is_updated_there(sai, page, qapp, monkeypatch):
    sai.mode = "too-old"
    bot = Bot(monkeypatch, qapp)
    widgets.background(sai.rules_reload, "web1", "h1", done=lambda result, error: widgets.warn(
        page, "Reload", f"Not reloaded: {error}"))
    bot.settle()
    assert "usage:" not in bot.boxes[0].text
    assert updated(sai) == ["h1"] and page.ran == []


def test_a_hosts_copy_these_lines_run_in_a_terminal_on_that_host(sai, page, qapp, monkeypatch):
    sai.mode = "block"
    bot = Bot(monkeypatch, qapp)
    monkeypatch.setattr(sai, "host_commands_terminal", lambda host, commands: ["ROOT", host, *map(" ".join, commands)])
    widgets.background(sai.rules_reload, "web1", "h1", done=lambda result, error: widgets.warn(
        page, "Reload", f"Not reloaded: {error}"))
    bot.settle()
    assert "copy these lines" not in bot.boxes[0].text
    assert [b.text() for b in bot.boxes[0].buttons][0] == "Run in a terminal on h1…"
    assert page.ran == [["ROOT", "h1", "sudo modprobe tun"]]


def test_an_explicit_host_still_wins(sai, page, qapp, monkeypatch):
    bot = Bot(monkeypatch, qapp)
    sai.host_run("h1", "pause", "web1")
    widgets.warn(page, "Sent", "Not kept: " + LOCKED, unlock_host="local")
    bot.settle()
    assert bot.passwords == ["Unlock secrets - this computer"]


# -- a status line -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("mode, button", [("locked", "Unlock…"), ("old-hint", "Update sandbox-ai on h1"),
                                          ("block", "Run in a terminal on h1…")])
def test_a_status_line_of_a_page_without_a_host_offers_the_fix_on_the_commands_host(sai, page, qapp, monkeypatch,
                                                                                  mode, button):
    sai.mode = mode
    bot = Bot(monkeypatch, qapp)
    monkeypatch.setattr(sai, "host_commands_terminal", lambda host, commands: ["ROOT", host, *map(" ".join, commands)])
    QVBoxLayout(page.centralWidget())
    label = widgets.plain_label("")
    page.centralWidget().layout().addWidget(label)
    page.centralWidget().refresh = lambda: None
    widgets.background(sai.rules_reload, "web1", "h1", done=lambda result, error: label.setText(
        f"h1: no answer: {error}"))
    bot.settle()
    shown = [b for b in page.centralWidget().findChildren(QtWidgets.QPushButton) if b.isVisible()]
    assert [b.text() for b in shown] == [button]
    sai.host_run("local", "x")  # (this machine said something meanwhile: the line's host is kept)
    QTest.mouseClick(shown[0], Qt.MouseButton.LeftButton)
    bot.settle()
    if mode == "locked":
        assert bot.passwords == ["Unlock secrets - h1"] and unlocked(sai) == ["h1"]
    elif mode == "old-hint":
        assert updated(sai) == ["h1"] and page.ran == []
    else:
        assert page.ran == [["ROOT", "h1", "sudo modprobe tun"]]


# -- a dialog or window that keeps its host as a plain attribute ------------------------------------------------------

@pytest.mark.parametrize("keeps", ["host", "instance", "callable"])
def test_the_host_of_a_dialog_is_its_plain_attribute_too(sai, page, qapp, keeps):
    dialog = QDialog(page)
    dialog.sai = sai
    if keeps == "host":
        dialog.host = "h1"
    elif keeps == "instance":
        dialog.instance = backend.Instance("session", "session:web1", "web1", host="h1")
    else:
        dialog.host = lambda: "h1"
    QVBoxLayout(dialog)
    inner = QWidget()
    dialog.layout().addWidget(inner)
    assert unlock_offer.host_of(inner) == "h1"
    assert update_offer.host_for((None, False), inner) == "h1"
    assert said_fix.host_for(said_fix.Fix([["sudo", "x"]]), inner) == "h1"
    dialog.host = QtWidgets.QLineEdit()  # (a field named host is no host)
    if keeps == "host":
        assert unlock_offer.host_of(inner) == "local"
    dialog.deleteLater()

