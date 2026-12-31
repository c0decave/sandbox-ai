"""The "why did it end" window shows the cause first in the theme's error colour, bold, the warnings below it in the
warning colour, the rest plain (0.2.83; the same structure as a failed start's message, failure.py). From `sandbox-ai
why NAME --json`; an older sandbox-ai on another host: its plain text."""
import json

import pytest

from sandbox_ai_app import i18n, why_view, widgets

FAILED = {"name": "q1", "state": "stopped", "ended": "2026-12-16T07:00:00Z", "ended_by": "start-failed",
          "words": "the start failed", "evidence": "the firewall could not be set up: nft refused its rules",
          "help": "read the log: sandbox-ai logs q1", "supervisor_tail": ["Error: nft said no"],
          "warnings": ["no checkpoint of the workspaces", "the secret FOO is kept in a plain file"],
          "last_commands": []}


class Sai:
    def __init__(self, record=None, text="q1 ended 2026-12-16T07:00:00Z: out of memory - the kernel's OOM killer\n"):
        self.record, self.text, self.asked = record, text, []

    def host_run(self, host, *args, timeout=120, input=None):
        self.asked.append((host, args))
        if "--json" in args:
            return (0, json.dumps(self.record), "") if self.record is not None else (2, "", "unknown option --json")
        return 0, self.text, ""


def test_the_cause_is_the_error_line_the_warnings_are_warnings_the_rest_is_text():
    parts = why_view.why_parts(Sai(FAILED), "local", "q1")
    assert parts["error"] == "the start failed - the firewall could not be set up: nft refused its rules"
    assert parts["warnings"] == ["no checkpoint of the workspaces", "the secret FOO is kept in a plain file"]
    assert "Error: nft said no" in parts["text"] and "read the log: sandbox-ai logs q1" in parts["text"]
    assert "2026-12-16T07:00:00Z" in parts["text"]
    assert "the start failed" not in parts["text"] and "no checkpoint" not in parts["text"]


def test_a_stop_and_a_clean_exit_are_no_error_and_a_start_that_has_not_ended_says_so():
    stop = {**FAILED, "ended_by": "stop", "words": "it was stopped", "evidence": "stopped by you", "warnings": []}
    parts = why_view.why_parts(Sai(stop), "local", "q1")
    assert parts["error"] is None and parts["text"].startswith("it was stopped - stopped by you")
    running = {"name": "q1", "state": "running", "ended_by": None, "evidence": "it has not ended: it is running"}
    parts = why_view.why_parts(Sai(running), "local", "q1")
    assert parts["error"] is None and "it has not ended" in parts["text"]


def test_an_older_sandbox_ai_gives_its_text_plain():
    sai = Sai(None)
    parts = why_view.why_parts(sai, "old-host", "q1")
    assert parts == {"error": None, "warnings": [], "text": sai.text.strip()}
    assert [args for _, args in sai.asked] == [("why", "q1", "--json"), ("why", "q1")]
    # a failed start in the old text: split as the start's message is
    old = Sai(None, text="sandbox-ai resume: Session failed to start: no pod\nwarning: slow disk\nLog: /l\n")
    parts = why_view.why_parts(old, "old-host", "q1")
    assert parts["error"] == "Session failed to start: no pod" and parts["warnings"] == ["slow disk"]


def test_every_start_and_the_hosts_view_stay_plain_text():
    sai = Sai({"ended": []}, text="No start ended in the last hour.\n")
    for name in (None, "--hosts"):
        assert why_view.why_parts(sai, "local", name) == {"error": None, "warnings": [],
                                                           "text": "No start ended in the last hour."}


def test_a_host_that_cannot_say_it_gives_the_hint_as_the_text():
    class Old:
        def host_run(self, host, *args, timeout=120, input=None):
            return 2, "", "sandbox-ai: unknown command why\n"
    parts = why_view.why_parts(Old(), "old-host", "q1")
    assert "cannot say it" in parts["text"] and parts["error"] is None


def test_the_window_colours_the_error_and_the_warnings(qapp, monkeypatch):
    seen = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "show_modeless", lambda box: seen.append(box))
    monkeypatch.setattr(widgets, "background", lambda function, *a, done, **k: done(function(*a), None))
    why_view.show_why(None, Sai(FAILED), "local", "q1")
    window = seen[-1]
    assert window.error_label.text().startswith("the start failed - ")
    assert window.error_label.property("role") == "notice-error" and window.error_label.font().bold()
    assert window.warning_label.property("role") == "notice-warn"
    assert window.warning_label.text().splitlines() == FAILED["warnings"]
    assert "read the log" in window.view.toPlainText() and not window.view.toPlainText().startswith("the start failed")
    window.deleteLater()


def test_a_window_without_error_and_warnings_is_the_text_alone(qapp, monkeypatch):
    seen = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "show_modeless", lambda box: seen.append(box))
    widgets.show_text(None, "T", "text", modal=False)
    assert seen[-1].error_label is None and seen[-1].warning_label is None and seen[-1].view.toPlainText() == "text"
    seen[-1].deleteLater()


def test_the_new_text_is_in_every_language():
    for text in ("Ended {when}", "What to do: {help}"):
        for language in ("de", "fi", "pl"):
            assert i18n.text_in(language, text, when="x", help="y") != text.format(when="x", help="y"), (language, text)


def test_an_older_hosts_failed_start_keeps_its_log_path_and_the_count_of_more_warnings():
    old = Sai(None, text="sandbox-ai resume: Session failed to start: no pod\nPodman said:\nError: x\nwarning: slow disk\n"
                         "+3 more warnings in the log\nLog: /state/sessions/s1/supervisor.log\n")
    parts = why_view.why_parts(old, "old-host", "q1")
    assert parts["error"] == "Session failed to start: no pod"
    assert parts["warnings"] == ["slow disk", i18n.tr("More warnings in the log: {count}", count=3)]
    assert parts["text"].splitlines()[:2] == ["Podman said:", "Error: x"]
    assert parts["text"].splitlines()[-1] == "Log: /state/sessions/s1/supervisor.log"


def test_a_supervisor_that_ended_without_a_word_is_the_error_its_last_heartbeat_a_line_its_fix_a_button():
    """0.2.91 (user report 2026-12-29: "no clear why"): an orphaned start's proven cause - or what was ruled out - is
    the error line, when it was last seen alive a line of its own, and a system journal it could not read offered as
    the text window's button (the launcher's block: a terminal of that host where sudo asks)."""
    from sandbox_ai_app import said_fix
    alive = "last seen alive 12:03:02 (210 MB; host memory 93 % used); it ended between 12:03:02 and 12:03:22"
    cause = ("its supervisor (PID 7) ended without a word: the cause was not found - ruled out: a kill by sandbox-ai "
             "itself; not checked: the kernel's OOM killer")
    orphan = {"name": "q1", "state": "orphaned", "ended_by": None, "cause_text": cause, "alive_text": alive,
              "evidence": f"its sandbox runs on without its supervisor: {cause}; {alive}; save your work in it, then: "
                          "sandbox-ai stop q1", "help": None, "supervisor_tail": [], "warnings": [],
              "fixes": [{"id": "journal:group", "commands": [["sudo", "usermod", "-aG", "systemd-journal", "user"]],
                         "verdict": "manual"}]}
    parts = why_view.why_parts(Sai(orphan), "nas", "q1")
    assert parts["error"] == (f"its sandbox runs on without its supervisor: {cause}; save your work in it, then: "
                              "sandbox-ai stop q1")
    assert parts["text"].splitlines()[0] == alive[:1].upper() + alive[1:]
    fix = said_fix.found(parts["text"], ran_on="nas")
    assert fix is not None and fix.lines() == ["sudo usermod -aG systemd-journal user"]
    crashed = {**FAILED, "ended_by": "crash", "words": "its supervisor crashed", "warnings": [],
               "evidence": "its supervisor (PID 7) ended without a word: it crashed: Segmentation fault at x.py:3 in f"}
    assert why_view.why_parts(Sai(crashed), "local", "q1")["error"].startswith(
        i18n.tr("its supervisor crashed") + " - its supervisor (PID 7) ended without a word: it crashed")
