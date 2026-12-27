"""Review 2026-12-21 r3 H1 ("the large white boxes"): a launcher's question notification never stays on the desktop
with buttons nobody listens to. It is not critical (a daemon keeps those until closed), it is closed as soon as the
question is answered anywhere else (the app, the web, the CLI) or the app or the web interface starts watching, and
at its deadline; a browser question has none (it waits until answered). Alarms stay critical."""
import importlib.util
import io
import json
from pathlib import Path
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("approvals_close_test", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)


class Shown:
    """notify-send --print-id --wait as a process: prints its id, then the action clicked (CLICK) or nothing until
    it is ended."""

    def __init__(self, click=None, after=0.0):
        self.argv, self.ended = None, threading.Event()
        self.click, self.after = click, after

    def __call__(self, argv, **kwargs):
        self.argv = argv
        shown = self

        class Out:
            def __iter__(self):
                yield "4711\n"
                if shown.click:
                    time.sleep(shown.after)
                    yield shown.click + "\n"
                    shown.ended.set()
                    return
                shown.ended.wait(30)

        class Process:
            stdout = Out()

            def poll(self):
                return 0 if shown.ended.is_set() else None

            def terminate(self):
                shown.ended.set()

            def wait(self, timeout=None):
                return 0
        return Process()


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "watched", lambda now=None: False)
    monkeypatch.setattr(ap, "desktop_level", lambda path=None: "all")
    monkeypatch.setattr(ap, "NOTIFICATION_LOOK", 0.05)
    (tmp_path / "1-1-1.json").write_text(json.dumps({"id": "1-1-1", "kind": "connect"}))
    return tmp_path


def asked(folder, shown, closed, **kwargs):
    result = []
    thread = threading.Thread(target=lambda: result.append(ap.desktop_question(
        "sandbox-ai asks", "connect to 192.0.2.9:5432", "1-1-1", folder=folder, popen=shown, closer=closed.append,
        answer_with=lambda *a, **k: None, **kwargs)), daemon=True)
    thread.start()
    return thread, result


def test_a_question_answered_elsewhere_closes_its_notification(folder):
    shown, closed = Shown(), []
    thread, result = asked(folder, shown, closed)
    time.sleep(0.3)
    assert closed == [] and thread.is_alive()
    (folder / "1-1-1.done").write_text(json.dumps({"decision": "allow"}))  # answered in the app
    thread.join(5)
    assert not thread.is_alive() and result == [None]
    assert closed == ["4711"], "closed on the desktop, never left with dead buttons"
    assert "--urgency=normal" in shown.argv and "--urgency=critical" not in shown.argv
    assert "--print-id" in shown.argv


def test_the_app_or_the_web_starting_to_watch_closes_it(folder, monkeypatch):
    shown, closed = Shown(), []
    thread, result = asked(folder, shown, closed)
    time.sleep(0.2)
    monkeypatch.setattr(ap, "watched", lambda now=None: True)
    thread.join(5)
    assert closed == ["4711"]


def test_its_deadline_closes_it_and_a_browser_question_has_none(folder):
    shown, closed = Shown(), []
    thread, _ = asked(folder, shown, closed, seconds=0)
    thread.join(10)
    assert closed == ["4711"]
    shown, closed = Shown(), []
    thread, _ = asked(folder, shown, closed, seconds=None, actions=ap.BROWSER_ACTIONS)
    time.sleep(6)
    assert thread.is_alive() and closed == [], "a browser question waits until it is answered"
    assert "--expire-time=0" in shown.argv
    (folder / "1-1-1.answer").write_text("{}")
    thread.join(5)
    assert closed == ["4711"]


def test_a_click_answers_and_leaves_nothing_to_close(folder):
    shown, closed, answered = Shown(click="once", after=0.1), [], []
    chosen = ap.desktop_question("t", "x", "1-1-1", folder=folder, popen=shown, closer=closed.append,
                                 answer_with=lambda ident, decision, scope, out, **k: answered.append(
                                     (decision, scope)))
    assert chosen == "once" and answered == [("allow", "once")] and closed == []


def test_the_launcher_closes_what_it_shows_when_it_ends(folder):
    shown, closed = Shown(), []
    thread, _ = asked(folder, shown, closed)
    time.sleep(0.3)
    ap.close_open_notifications()
    assert closed == ["4711"]
    shown.ended.set()
    thread.join(5)


def test_notifications_that_are_no_alarm_are_not_critical(monkeypatch):
    """r3 L5: a limit reached, a budget, a burst of questions: they expire; only an alarm stays until closed."""
    monkeypatch.setattr(ap, "shows", lambda alarm=False: True)
    monkeypatch.setattr(ap.sys, "platform", "linux")
    monkeypatch.setattr(ap.shutil, "which", lambda name: "/usr/bin/" + name)
    sent = []
    monkeypatch.setattr(ap.LOG, "run", lambda topic, what, argv, **kw: sent.append(argv))
    ap.desktop_notification("sandbox-ai: limit reached", "x")
    ap.desktop_notification("sandbox-ai: a canary went off", "x", alarm=True)
    assert "--urgency=normal" in sent[0] and "--urgency=critical" in sent[1]
