"""A sandbox that ended says why in the app (user report 2026-11-27: all their sandboxes ended at the same moment, here
and on a host over SSH, "kA warum"): one notification when several end within seconds of each other (not one each),
a single unexpected end as the notification settings say, a terminal tab's last line and its tooltip, the Operator
window's heading and Why…, the Sessions row's Why… (its right-click menu and button) - each with the full text of
`sandbox-ai why NAME` on the start's host."""
import json

import pytest

pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, why_view, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests


def ended(host, name, ended_by, at, status=None, evidence="x"):
    return (host, name, {"ended_by": ended_by, "ended_evidence": evidence, "ended": at, "status": status})


def test_one_notification_for_several_ends_and_none_for_a_stop():
    notes = why_view.EndNotices()
    for row in (ended("local", "q1", "signal", "2026-11-27T16:00:01Z"),
                ended("local", "q2", "signal", "2026-11-27T16:00:02Z"),
                ended("local", "q3", "unknown", "2026-11-27T16:00:04Z"),
                ended("local", "q4", "stop", "2026-11-27T16:00:03Z"),  # stopped by you: no news
                ended("local", "q5", "agent-exit", "2026-11-27T16:00:03Z", status=0)):  # its own clean end
        notes.seen(*row)
    found = notes.take()
    assert len(found) == 1
    assert found[0]["title"].startswith("3 sandboxes ended at ")
    assert found[0]["text"] == "A cause outside them, not each one's own: q1, q2, q3. Why… says more."
    assert found[0]["target"] == ("local", None)
    assert notes.take() == []  # said once


def test_a_single_unexpected_end_and_ends_on_two_hosts():
    notes = why_view.EndNotices()
    notes.seen(*ended("local", "q1", "oom", "2026-11-27T16:00:01Z",
                      evidence="the kernel's OOM killer ended 2 processes in the sandbox"))
    notes.seen(*ended("local", "q2", "agent-exit", "2026-11-27T17:00:01Z", status=1))  # failed: news
    found = notes.take()
    assert [n["title"] for n in found] == ["q1 ended: out of memory", "q2 ended: the agent ended by itself"]
    assert found[0]["text"].startswith("the kernel's OOM killer ended 2 processes") and \
        found[0]["target"] == ("local", "q1")
    notes.seen(*ended("local", "q1", "signal", "2026-11-27T16:00:01Z"))
    notes.seen(*ended("coding-101", "c3", "unknown", "2026-11-27T16:00:40Z"))
    across = notes.take()
    assert len(across) == 1 and across[0]["title"].startswith("2 sandboxes ended at ")
    assert across[0]["text"] == ("On this machine and on coding-101: a cause between them - the network, or the "
                                 "provider. Why… says more.")
    assert across[0]["target"] == ("local", "--hosts")


def test_the_why_text_comes_from_the_starts_host(monkeypatch):
    asked = []

    class Sai:
        def host_run(self, host, *args, timeout=120, input=None):
            asked.append((host, args))
            return 0, "q1 ended 2026-11-27T16:00:01Z: out of memory - ...\n", ""
    assert why_view.why_text(Sai(), "coding-101", "q1").startswith("q1 ended ")
    assert asked == [("coding-101", ("why", "q1"))]

    class Old:
        def host_run(self, host, *args, timeout=120, input=None):
            return 2, "", "sandbox-ai: unknown command why\n"
    assert "this host's sandbox-ai cannot say it" in why_view.why_text(Old(), "old-host", "q1")
    assert why_view.last_line({"ended_by": "signal", "words": "its supervisor was ended by a signal",
                               "evidence": "the supervisor got SIGHUP"}, "q1") == \
        "[sandbox-ai: it ended: ended by a signal - the supervisor got SIGHUP. More: right-click › Why…]"
    assert why_view.last_line({"ended_by": "stop", "words": "it was stopped", "evidence": "x"}, "q1") is None


def test_the_sessions_row_and_its_menu_have_why(window, monkeypatch):
    window.build_pages()
    page = window.sandboxes
    assert "Why…" in [text.strip() for text, _ in widgets.menu_entries(widgets.menu_of(page.table))]
    stopped = backend.Instance("session", "session:q1", "q1", run=None, session="q1", agent="claude", state="stopped",
                               record={"ended_by": "signal", "ended_evidence": "the supervisor got SIGTERM"})
    running = backend.Instance("session", "session:q2", "q2", run="r2", session="q2", agent="claude",
                               state="running", record={})
    assert page.why_reason(stopped) is None
    assert page.why_reason(running) == "It runs: it has not ended."
    shown = []
    monkeypatch.setattr(why_view, "show_why", lambda parent, sai, host, name, owner=None: shown.append((host, name)))
    page.current = lambda: stopped
    page.why()
    assert shown == [("local", "q1")]


def test_the_operator_heading_says_why_it_ended(window, monkeypatch):
    from sandbox_ai_app import operator_window
    window.build_pages()
    stopped = backend.Instance("session", "session:q1", "q1", run=None, session="q1", agent="claude", state="stopped",
                               record={"ended_by": "oom", "ended_evidence": "the kernel's OOM killer ended 2"})
    found = operator_window.heading_cause(stopped)
    assert found == "ended: out of memory"
    assert operator_window.heading_cause(backend.Instance("session", "session:q2", "q2", run="r", session="q2",
                                                          agent="claude", state="running", record={})) is None


def test_a_terminal_tab_of_an_ended_start_says_why_last(qapp, monkeypatch):
    from sandbox_ai_app import terminal
    sent, tips = [], {}

    class View:
        start_host, start_name, tab_title, exit_status = "local", "q1", "attach q1", 1

        class bridge:  # noqa: N801 - the tab's pseudo-terminal: what it is sent
            @staticmethod
            def _send(data):
                sent.append(data)

    class Tabs:
        def indexOf(self, view):  # noqa: N802 - Qt's name
            return 0

        def tabToolTip(self, index):  # noqa: N802
            return "sandbox-ai attach q1"

        def setTabToolTip(self, index, text):  # noqa: N802
            tips[index] = text
    page = type("Page", (), {"tabs": Tabs()})()
    record = {"ended_by": "oom", "words": "x", "evidence": "the kernel's OOM killer ended 2 processes"}
    terminal.TerminalsPage.ended_why(page, View(), record, None)
    assert sent == ["\r\n[sandbox-ai: it ended: out of memory - the kernel's OOM killer ended 2 processes. More: "
                    "right-click › Why…]\r\n".encode()]
    assert tips[0] == ("sandbox-ai attach q1\nWhy it ended: out of memory - the kernel's OOM killer ended 2 processes. "
                       "More: right-click › Why…")
    sent.clear()
    terminal.TerminalsPage.ended_why(page, View(), {"ended_by": "stop"}, None)  # a stop: nothing added
    terminal.TerminalsPage.ended_why(page, View(), None, OSError("no answer"))
    assert sent == []


def test_ends_seen_by_the_sessions_page_become_one_notification(window, monkeypatch):
    from sandbox_ai_app import ui
    window.build_pages()
    page = window.sandboxes
    told = []
    monkeypatch.setattr(window, "notify", lambda title, text, level="warning", action=None, always=False:
                        told.append((title, text, level, action and action[0], always)))

    def start(name, state, **record):
        return backend.Instance("session", f"session:{name}", name, run=None, session=name, agent="claude",
                                state=state, record=record)
    ui.log_instance_changes(page, "local", [start("q1", "running"), start("q2", "running")])
    later = [start("q1", "stopped", ended_by="signal", ended="2026-11-27T16:00:01Z"),
             start("q2", "stopped", ended_by="user-session-ended", ended="2026-11-27T16:00:02Z")]
    monkeypatch.setattr(ui.QTimer, "singleShot", lambda ms, function: None)  # (told below at once)
    ui.log_instance_changes(page, "local", later)
    page.tell_ends()
    assert len(told) == 1 and told[0][0].startswith("2 sandboxes ended at ") and told[0][3] == "Why…"
    # (an error, shown whatever the notification setting says - hotfix 0.2.90: "I only ever notice by chance")
    assert told[0][2] == "error" and told[0][4] is True


def test_class_review_r2c5_why_of_a_name_that_is_gone_or_a_host_not_reached_never_says_update(env, monkeypatch):
    """Class review R2C-5: the Why window said "this host's sandbox-ai cannot say it - update it (sandbox-ai hosts
    update local): Traceback ..." for a start that is gone (deleted or renamed meanwhile; the Operator window's Why of
    a start that no longer runs) - and the same "update it" for a host that SSH did not reach. "Update it" is said
    only when that sandbox-ai does not know `why`; this machine's update is `sandbox-ai update`."""
    monkeypatch.setenv("HOME", str(env / "home"))
    (env / "home").mkdir()
    parts = why_view.why_parts(backend.SandboxAI(), "local", "nosuch")  # (this machine's real sandbox-ai)
    shown = json.dumps(parts)
    assert "update" not in shown and "Traceback" not in shown, shown
    assert "nothing named nosuch runs or is kept" in shown, shown

    class Unreached:
        def host_run(self, host, *args, timeout=120, input=None):
            return 255, "", "ssh: connect to host lab-102 port 22: Connection refused\n"
    said = why_view.why_text(Unreached(), "lab-102", "q1")
    assert "update" not in said and said.startswith("lab-102 cannot be reached: ssh: connect"), said

    class Old:
        def host_run(self, host, *args, timeout=120, input=None):
            return 2, "", "sandbox-ai: unknown command 'why'; see sandbox-ai --help\n"
    assert "(sandbox-ai hosts update old-host)" in why_view.why_text(Old(), "old-host", "q1")
    here = why_view.why_text(Old(), "local", "q1")
    assert "(sandbox-ai update)" in here and "hosts update local" not in here, here
