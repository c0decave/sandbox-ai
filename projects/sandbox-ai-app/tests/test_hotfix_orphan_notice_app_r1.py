"""Review of the 0.2.90 orphan notices in the app (hotfix r1): orphans seen together on a host are ONE notice; what
was told is kept per run in the app's state, so a restart of the app does not tell it again; a notice whose starts
are no longer orphaned (stopped, resumed) goes, and their tabs lose the mark; a tab is marked once from its own
tooltip (marked again: never split or escaped twice), and a tab attached after the notice is marked too; a guess
says "probably", a time no record has says "first seen orphaned"; a failed start whose tab said why is not told a
second time; the problem in a tab's tooltip is shown, never read as markup."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, terminal, ui, ui_shell, why_view  # noqa: E402
from test_hotfix_orphan_notice_app import CAUSE, orphan, page, running  # noqa: E402,F401
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests


class Toast:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def telling(window, monkeypatch):  # noqa: F811
    told = []

    def notify(title, text, level="warning", action=None, always=False):
        told.append((title, text, level, always, action))
        return Toast()
    monkeypatch.setattr(window, "notify", notify)
    return told


def test_orphans_seen_together_are_one_notice_and_told_once_per_run_across_a_restart(window, page,
                                                                                     monkeypatch):  # noqa: F811
    told = telling(window, monkeypatch)
    lost, gone = orphan("lost", "codex-lost1"), orphan("gone", "codex-gone1")
    page.instances = {lost.key: lost, gone.key: gone}
    ui.log_instance_changes(page, "local", [lost, gone])
    assert len(told) == 1, told
    title, text, level, always, _ = told[0]
    assert title == "2 starts on this machine run without their supervisor" and level == "error" and always
    assert "lost: its supervisor got a signal" in text and "gone: its supervisor got a signal" in text
    # the app restarted: what was told is in its state (the page's memory of this run gone)
    for key in ("orphans_told_list", "logged_states", "orphan_notices"):
        page.__dict__.pop(key, None)
    ui.log_instance_changes(page, "local", [lost, gone])
    assert len(told) == 1, told


def test_a_notice_goes_once_its_start_is_no_longer_orphaned(window, page, monkeypatch):  # noqa: F811
    told = telling(window, monkeypatch)
    unmarked = []
    monkeypatch.setattr(window.terminals, "unmark_orphaned", lambda host, name: unmarked.append((host, name)))
    lost = orphan()
    page.instances = {lost.key: lost}
    ui.log_instance_changes(page, "local", [lost])
    assert len(told) == 1
    toast = page.orphan_notices[0]["toast"]
    ui.log_instance_changes(page, "local", [lost])  # still orphaned: it stays
    assert not toast.closed
    ui.log_instance_changes(page, "local", [running()])  # resumed
    assert toast.closed and unmarked == [("local", "lost")] and page.orphan_notices == []


def test_a_guess_says_probably_and_a_time_without_record_says_first_seen():
    record = orphan(cause={**CAUSE, "cause": "unit-ended", "guess": True, "when_is_first_seen": True}).record
    found = why_view.orphan_notice("local", "lost", record)
    assert found["title"] == "lost runs without its supervisor: probably it was ended with the app or terminal " \
                             "that started it", found
    assert found["text"].splitlines()[1].startswith("First seen orphaned at "), found
    assert why_view.orphan_notice("local", "lost", orphan().record)["text"].splitlines()[1].startswith("Since ")


def test_the_problem_in_a_tabs_tooltip_is_shown_never_read_as_markup(qapp):
    tabs = ui_shell.ProjectTabs()
    index = tabs.add({"key": "session:lost", "kind": "session", "name": "lost", "id": "lost", "path": "",
                      "agent": "codex", "backend": "podman", "state": "orphaned",
                      "problem": "lost runs without its supervisor\n<b>Error</b>: <img src=x>"})
    tip = tabs.tabToolTip(index)
    assert "&lt;b&gt;Error&lt;/b&gt;: &lt;img src=x&gt;" in tip and "<b>" not in tip and "<img" not in tip, tip
    assert tip.endswith("</p>") and "\nlost runs without its supervisor\n" in tip, tip


class View(QtWidgets.QWidget):
    start_host, start_name = "local", "lost"

    class bridge:  # noqa: N801
        sent = []

        @classmethod
        def _send(cls, data):
            cls.sent.append(data)


def tab_page(monkeypatch):
    monkeypatch.setattr(terminal, "TerminalView", View)
    monkeypatch.setattr(terminal.host_shell, "of", lambda view: None)
    tabs = QtWidgets.QTabWidget()
    names = ("mark_orphaned", "unmark_orphaned", "mark_if_orphaned", "shows_start", "mark_orphaned_tab",
             "has_start_tab")
    made = type("Page", (), {name: getattr(terminal.TerminalsPage, name) for name in names})()
    made.tabs, made.instance_of = tabs, lambda view: None
    return made


def test_a_tab_is_marked_from_its_own_tooltip_once_and_a_later_tab_too(qapp, monkeypatch):
    made = tab_page(monkeypatch)
    View.bridge.sent = []
    first = View()
    made.tabs.addTab(first, "lost")
    made.tabs.setTabToolTip(0, "Agent: sandbox-ai attach lost")
    made.mark_orphaned("local", "lost", "lost runs without its supervisor\n<b>why</b>")
    made.mark_orphaned("local", "lost", "lost runs without its supervisor\n<b>why</b> - again")
    assert made.tabs.tabToolTip(0) == "Agent: sandbox-ai attach lost\nlost runs without its supervisor\n" \
                                      "<b>why</b> - again", made.tabs.tabToolTip(0)
    assert len(View.bridge.sent) == 2  # (a line in the terminal for each new text, once)
    later = View()
    made.tabs.addTab(later, "lost (2)")
    made.tabs.setTabToolTip(1, "Agent: sandbox-ai attach lost")
    made.mark_if_orphaned(later)  # (TerminalsPage.open does this for each tab it opens)
    assert made.tabs.tabToolTip(1).endswith("<b>why</b> - again") and made.has_start_tab("local", "lost")
    made.unmark_orphaned("local", "lost")
    assert made.tabs.tabToolTip(0) == "Agent: sandbox-ai attach lost" == made.tabs.tabToolTip(1)
    third = View()
    made.tabs.addTab(third, "lost (3)")
    made.mark_if_orphaned(third)  # (no longer orphaned: not marked)
    assert made.tabs.tabToolTip(2) == ""


def test_a_failed_start_whose_tab_said_why_is_not_told_again(window, page, monkeypatch):  # noqa: F811
    seen = []
    monkeypatch.setattr(why_view.EndNotices, "seen", lambda self, host, name, record: seen.append(name))
    failed = backend.Instance("session", "session:lost", "lost", run="codex-lost1", session="lost", agent="codex",
                              state="stopped", record={"kind": "session", "state": "stopped",
                                                       "ended_by": "start-failed"})
    page.start_tab = lambda host, name: True
    page.note_ends("local", [failed])
    assert seen == []
    page.start_tab = lambda host, name: False  # (started elsewhere: told)
    page.note_ends("local", [failed])
    assert seen == ["lost"]
