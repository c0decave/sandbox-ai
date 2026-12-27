"""What goes on after a resume is never dropped (live audit round 6, G9; G4).

G9, as seen live: a stopped session on a host, "What it may reach…" → "Resume a6live-s1 on mac and go on?" → Yes: it
was resumed, and the continued `net show` then failed ("… does not run now (running; see sandbox-ai list)") - no
window, no message box. sandbox-ai's commands now wait for the run to be registered (up to 20 s; then "NAME was
started, but its sandbox is not among the running ones yet"); and here, centrally (again.py, live_fixes,
widgets.background): a background call that the continued action starts and that fails is SHOWN - its words first,
with Try again (the same call once more, with its own handler) - unless its handler showed it in a box itself.

G4: `net` on a paused session of a macOS host answers "the sandbox is paused: resume it first (sandbox-ai resume
NAME)": the resume is offered and the change goes on - never the Allow dialog of a paused session left as it is.

A faked launcher with the real launcher's words and exit statuses, real buttons, real clicks, the real
widgets.background (threads)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QPushButton  # noqa: E402

from sandbox_ai_app import again, live_fixes, widgets  # noqa: E402
from r6_fake import Launcher, wait  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401

NOT_YET = ("sandbox-ai net: web1 was started, but its sandbox is not among the running ones yet (see sandbox-ai "
           "list): try again in a moment\n")
NOT_RUNNING = "sandbox-ai net: web1 does not run now (running; see sandbox-ai list)\n"


class Answers:
    """widgets.choose answered: every question recorded ((title, text, the choices' words)); the resume's question
    with yes, the failure's with AGAIN (True: "Try again", False: Cancel)."""

    def __init__(self, monkeypatch, again_=True):
        self.asked, self.again = [], again_

        def choose(parent, title, text, choices, cancel=None, destructive=()):
            self.asked.append((str(title), str(text), [words for _key, words in choices]))
            keys = [key for key, _words in choices]
            if "again" in keys:
                return "again" if self.again else None
            return keys[0]
        monkeypatch.setattr(widgets, "choose", choose)
        monkeypatch.setattr(live_fixes, "choose", choose)

    def failures(self):
        return [asked for asked in self.asked if "Try again" in asked[2]]


def continued(top, host, handler=None):  # noqa: F811
    """A button of the page whose action reads what web1 on HOST may reach (`net show`, in the background) and puts
    a failure into a line of the page only - as the Approvals page's "Cannot read it: …" does."""
    line = QLabel("", top.page)
    button = QPushButton("What it may reach…", top.page)
    top.page.layout().addWidget(line)
    top.page.layout().addWidget(button)
    shown = []

    def done(result, error):
        status, out, err = result if error is None else (1, "", str(error))
        shown.append(status)
        if handler is not None:
            handler(status, out, err)
        line.setText("" if status == 0 else f"Cannot read it: {err or out}")
    button.clicked.connect(lambda *_: widgets.background(top.sai.host_run, host, "net", "show", "web1", "--json",
                                                         owner=top.page, timeout=60, done=done))
    return button, line, shown


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("words", [NOT_YET, NOT_RUNNING])
@pytest.mark.parametrize("try_again", [True, False])
def test_what_goes_on_after_the_resume_of_a_stopped_session_and_fails_is_shown(top, qapp, monkeypatch, host, words,  # noqa: F811
                                                                             try_again):
    refuse = [1]  # (the continued read fails once: the sandbox is not registered yet)

    def answer(at, said):
        if said[:2] == ("net", "show") and refuse[0]:
            refuse[0] -= 1
            return 1, "", words
        return None
    launcher = Launcher(monkeypatch, top.sai, {}, answer=answer)
    answers = Answers(monkeypatch, try_again)
    button, line, shown = continued(top, host)
    resumed = []
    why = live_fixes.stopped_reason("It does not run.", "web1", host, lambda: resumed.append(1), lambda: bool(resumed))
    widgets.set_enabled(button, False, why)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)  # (a click offers the fix: resume and go on)
    assert wait(qapp, lambda: shown), "the action did not go on after the resume"
    assert resumed == [1] and "Resume web1" in answers.asked[0][1]
    assert wait(qapp, lambda: answers.failures()), ("the continued action failed and nothing was shown", line.text())
    (title, text, choices), = answers.failures()
    assert text.startswith(words.strip()[len("sandbox-ai net: "):][:40]) or words.strip()[12:60] in text.split("\n")[0], \
        "the error first"
    assert "web1" in text and "resumed" in text and choices == ["Try again"]
    if try_again:
        assert wait(qapp, lambda: len(launcher.sent("net", "show", host=host)) == 2), "not tried again"
        assert wait(qapp, lambda: shown == [1, 0] and line.text() == ""), "its own handler takes the second answer"
        assert len(answers.failures()) == 1
    else:
        assert len(launcher.sent("net", "show")) == 1 and shown == [1]


@pytest.mark.parametrize("host", ["local", "h1"])
def test_a_paused_sessions_continued_action_that_fails_is_shown_too(top, qapp, monkeypatch, host):  # noqa: F811
    """"Resume and go on" of a paused start (live_fixes.reason → resume_then): the same rule."""
    refuse = [1]

    def answer(at, said):
        if said[:2] == ("net", "show") and refuse[0]:
            refuse[0] -= 1
            return 1, "", NOT_YET
        return None
    launcher = Launcher(monkeypatch, top.sai, {}, answer=answer)
    answers = Answers(monkeypatch)
    button, line, shown = continued(top, host)
    widgets.set_enabled(button, False, live_fixes.reason("It is paused: resume it first.", host, "web1"))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: answers.failures()), (launcher.asked, line.text())
    assert launcher.sent("resume", host=host), "resumed on its host"
    assert wait(qapp, lambda: shown == [1, 0])


def test_a_failure_its_own_handler_showed_in_a_box_is_not_said_twice(top, qapp, monkeypatch):  # noqa: F811
    launcher = Launcher(monkeypatch, top.sai, {}, answer=lambda at, said: (1, "", NOT_YET) if said[:2] == (
        "net", "show") else None)
    answers = Answers(monkeypatch)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    button, line, shown = continued(top, "h1", handler=lambda status, out, err: widgets.warn(
        top.page, "What it may reach", err))
    resumed = []
    widgets.set_enabled(button, False, live_fixes.stopped_reason("It does not run.", "web1", "h1",
                                                                 lambda: resumed.append(1), lambda: bool(resumed)))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: shown)
    assert wait(qapp, lambda: any("not among the running ones" in said[1] for said in widgets.SHOWN))
    assert answers.failures() == [] and len(launcher.sent("net", "show")) == 1


def test_a_call_of_no_continued_action_is_left_to_its_handler(top, qapp, monkeypatch):  # noqa: F811
    """A page's own read that fails says it in its line, as ever: only what goes on after a resume is forced out."""
    Launcher(monkeypatch, top.sai, {}, answer=lambda at, said: (1, "", NOT_RUNNING) if said[:2] == ("net", "show")
             else None)
    answers = Answers(monkeypatch)
    button, line, shown = continued(top, "h1")
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: shown == [1]) and "Cannot read it" in line.text()
    assert answers.asked == [] and again.continued() is None


# -- G4: `net` on a paused session ------------------------------------------------------------------------------------

PAUSED = "sandbox-ai net: the sandbox is paused: resume it first (sandbox-ai resume web1), then change it\n"


@pytest.mark.parametrize("host", ["local", "h1"])
def test_net_on_a_paused_session_offers_the_resume_and_goes_on(top, qapp, monkeypatch, host):  # noqa: F811
    """A warning with the launcher's "the sandbox is paused: resume it first (sandbox-ai resume NAME)" - any page's
    `net allow`, `net show`, `net revoke` - is the resume's question in its place, on the host the command ran on;
    then what failed runs again. Never the command to type."""
    paused = [True]

    def answer(at, said):
        if said[:1] == ("resume",):
            paused[0] = False
            return 0, "", ""
        if said[:2] == ("net", "allow") and paused[0]:
            return 1, "", PAUSED
        return None
    launcher = Launcher(monkeypatch, top.sai, {}, answer=answer)
    answers = Answers(monkeypatch)
    button = QPushButton("Allow…", top.page)
    top.page.layout().addWidget(button)
    said = []

    def done(result, error):
        said.append(result[0])
        if result[0] != 0:
            widgets.warn(top.page, "Allow", result[2])
    button.clicked.connect(lambda *_: widgets.background(
        top.sai.host_run, host, "net", "allow", "web1", "--allow-host", "example.org", owner=top.page, timeout=60,
        work=True, done=done))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: answers.asked), "no question: the refusal was left as words"
    title, text, choices = answers.asked[0]
    assert choices == ["Resume and go on"] and "Resume web1" in text and "sandbox-ai resume" not in text
    assert wait(qapp, lambda: said == [1, 0]), (said, launcher.asked)
    assert [at for at, _ in launcher.sent("resume")] == [host]
    assert len(launcher.sent("net", "allow", host=host)) == 2


# -- G4 on the Sessions page: a paused start of a host ----------------------------------------------------------------

from test_r5_canary_refusal import page, session  # noqa: E402,F401
from test_ui import window  # noqa: E402,F401


def test_a_paused_start_of_a_host_offers_the_resume_on_what_asks_its_supervisor(page, qapp):  # noqa: F811
    """Live: Allow… of a paused session of a macOS host opened its dialog, whose command the host then refused ("the
    sandbox is paused: resume it first"). The buttons that ask the sandbox's supervisor say "It is paused: resume
    it first." and a click offers that resume (then the button's own) - as for a paused start of this machine."""
    from sandbox_ai_app.ui_sessions_data import ASKS_SUPERVISOR
    keys = [key for key in ASKS_SUPERVISOR if key in page.run_named]
    assert "allow" in keys and len(keys) >= 3, keys
    page.update_remote_buttons(session("web1", "paused", host="h1"))
    for key in keys:
        button = page.run_named[key]
        assert button.isEnabled() and button.property("fix") == "true", key
        assert widgets.fix_of(button) is not None and "It is paused: resume it first." in button.toolTip(), key
    page.update_remote_buttons(session("web1", "running", host="h1"))
    for key in keys:
        assert widgets.fix_of(page.run_named[key]) is None, key
