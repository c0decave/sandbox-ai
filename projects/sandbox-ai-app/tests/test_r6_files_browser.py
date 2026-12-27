"""File manager › Open in the browser: a refusal is a warning with its fix, then the file opens (audit r6 F11).

A start paused by a canary gave the raw refusal in the line and an [OK] box; locked, too old and the copy-lines
block had their button only on the line, behind an information box. Now each is its fix's own question or button -
the canary's question, the primary password's, "Run in a terminal…" - on the start's host, and then the browser's
start (or the open) runs once more by itself."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, canary_pause, files_page, said_fix, unlock_offer, widgets  # noqa: E402
from test_files_page import select, setup  # noqa: E402,F401
from test_files_open_browser import SESSION_BROWSER, actions_of, stood_in, target  # noqa: E402,F401
from r6_fake import Asks, BLOCK, CANARY, LOCKED, WHAT  # noqa: E402


@pytest.fixture
def page_of(stood_in, monkeypatch):  # noqa: F811
    """The page with a start web1 that has no browser yet (HOST: where it runs); what was asked, what was resumed."""
    monkeypatch.setattr(widgets, "AUTO_FIX", True, raising=False)  # (a warning goes on to its fix, as with a human)
    monkeypatch.setattr(canary_pause, "ANSWERED", {})
    monkeypatch.setattr(canary_pause, "SEEN", {})
    stood_in.resumed = []
    stood_in.page.sai.secrets_unlock = lambda *args, **kwargs: None
    stood_in.page.sai.canary_resume = lambda host, run: stood_in.resumed.append((host, run)) or (0, "", "")
    stood_in.asks = Asks(monkeypatch, files_page, canary_pause)

    def make(host, browser=None):
        stood_in.page.browser_targets = [target(stood_in.ws, "web1", browser=browser, can_start=True,
                                                extra={"host": host})]
        select(stood_in.page.left, "a.txt")
        return stood_in
    return make


def answers_then(stood, name, refusal, good):
    """The command NAME refuses once with REFUSAL, then answers GOOD."""
    left = [backend.AgentsRefused(refusal.strip(), "", {}), good]

    def run(*args):
        stood.calls.append((name, *args))
        answer = left.pop(0) if left else good
        if isinstance(answer, Exception):
            raise answer
        return answer
    setattr(stood.page.sai, name, run)


STARTED = {"ok": True, "kind": "chromium", "control": "human", "message": "started"}
OPENED = {"ok": True, "message": "web1: opening /work/a.txt", "notes": []}


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("command", ["browser_start", "browser_open"])
def test_a_canary_paused_start_is_the_canarys_question_and_then_the_file_opens(page_of, wait, host, command):
    stood = page_of(host, None if command == "browser_start" else "present")
    answers_then(stood, command, CANARY, STARTED if command == "browser_start" else OPENED)
    stood.answers["browser_open"] = OPENED
    actions_of(stood.page, stood.page.left)[SESSION_BROWSER].trigger()
    assert wait(lambda: stood.asks.of("canary-resume")), stood.page.message.text()
    assert WHAT in stood.asks.of("canary-resume")[0]
    assert "canaries resume" not in stood.page.message.text(), "the line never shows the command to type"
    assert wait(lambda: stood.resumed == [(host, "web1")]), "resumed on the start's host"
    assert wait(lambda: [call[0] for call in stood.calls][-1] == "browser_open" and
                "opening /work/a.txt" in stood.page.message.text()), (stood.calls, stood.page.message.text())
    assert [call[0] for call in stood.calls].count(command) == 2, "what was refused ran once more"
    assert len(stood.asks.of("canary-resume")) == 1


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("said", [LOCKED, BLOCK])
def test_a_refused_browser_start_is_its_fix_on_the_starts_host_and_then_goes_on(page_of, monkeypatch, wait, host, said):
    stood = page_of(host)
    answers_then(stood, "browser_start", said, STARTED)
    fixed = []
    monkeypatch.setattr(unlock_offer, "offer", lambda widget, sai, where, then=None, **kw: (
        fixed.append(("unlock", where)), then and then()))
    monkeypatch.setattr(said_fix, "box_button", lambda box, parent, fix, then, ran_on=None: (
        fixed.append(("block", said_fix.host_for(fix, parent, ran_on))), then and then()))
    actions_of(stood.page, stood.page.left)[SESSION_BROWSER].trigger()
    assert wait(lambda: fixed), stood.page.message.text()
    assert fixed == [("unlock" if said is LOCKED else "block", host)]
    assert "copy these lines" not in stood.page.message.text() and "\\x0a" not in stood.page.message.text()
    assert wait(lambda: [call[0] for call in stood.calls] == ["browser_start", "browser_start", "browser_open"]), \
        stood.calls
