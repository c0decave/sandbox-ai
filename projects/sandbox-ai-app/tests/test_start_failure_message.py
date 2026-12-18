"""A failed start or resume shows its reason first - the theme's error colour, bold -, the warnings that matter below
it, the rest behind Show details… (0.2.83; user 2026-12-16: "where is the reason?")."""
import pytest
from sandbox_ai_app import failure, i18n, theme, widgets

CAUSE = ("the firewall could not be set up: nft refused its rules "
         "(netlink: Error: Could not process rule: Message too long)")
OUTPUT = ("agent-sandbox: starting the sandbox: its firewall, connection proxy and the agent…\n"
          "agent-sandbox: privacy: /w/one: 3 files would be shared\n"
          f"sandbox-ai resume: Session failed to start: {CAUSE}\n"
          "warning: no checkpoint of the workspaces at this start\n"
          "warning: the secret FOO is kept in a plain file\n"
          "+3 more warnings in the log\n"
          "Log: /state/sessions/s1/supervisor.log\n")


def test_the_message_of_a_failed_start_is_split_into_its_parts():
    assert failure.split(OUTPUT) == {
        "error": f"Session failed to start: {CAUSE}", "body": "",
        "warnings": ["no checkpoint of the workspaces at this start", "the secret FOO is kept in a plain file"],
        "skipped": 3, "log": "/state/sessions/s1/supervisor.log", "lead": ""}
    assert failure.split("Some other failure: x\n") is None and failure.split("") is None


def test_a_restart_that_failed_gives_its_first_line_as_the_body():
    text = ("sandbox-ai resume: q1 is stopped, its HOME and conversation kept: start it again with: sandbox-ai resume "
            "q1\nWhy: Session failed to start: Podman did not create the pod\n  -> check the host\nPodman said:\n"
            "Error: x\nLog: /l\n")
    parts = failure.split(text)
    assert parts["error"] == "Session failed to start: Podman did not create the pod"
    assert parts["body"].splitlines() == [
        "q1 is stopped, its HOME and conversation kept: start it again with: sandbox-ai resume q1",
        "  -> check the host", "Podman said:", "Error: x"]


@pytest.fixture
def shown(qapp, monkeypatch):
    seen = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "show_modeless", lambda box: seen.append(box))
    monkeypatch.setattr(widgets, "show_veiled", lambda box: seen.append(box))
    return seen


def test_a_warning_with_a_failed_start_in_it_is_one_error_line_the_warnings_and_details(shown):
    widgets.warn(None, "Resume s1", OUTPUT, modal=False)
    box = shown[-1]
    assert isinstance(box, widgets.MessageDialog)
    assert box.error_label.text() == f"Session failed to start: {CAUSE}"
    assert box.error_label.property("role") == "notice-error" and box.error_label.font().bold()
    assert box.warning_label.property("role") == "notice-warn"
    lines = box.warning_label.text().splitlines()
    assert lines == ["no checkpoint of the workspaces at this start", "the secret FOO is kept in a plain file",
                     i18n.tr("More warnings in the log: {count}", count=3)]
    assert box.text.toPlainText() == ""  # nothing else said above the details
    assert "privacy:" in box.details.toPlainText() and "starting the sandbox" in box.details.toPlainText()  # all of it
    assert box.details_button.text() == i18n.tr("Show details…")  # (behind Details: not above)


def test_the_lines_a_caller_put_before_a_failed_start_stay_at_the_top(shown):
    """Review of 2026-12-17 (L4): the lines before the "Session failed to start" heading were dropped from the text -
    and from the details too when the caller passed its own. A caller's lead line stays at the top of the message;
    the command's own lines before the heading (agent-sandbox: ..., sandbox-ai ...: ...) stay behind Details."""
    assert failure.split("Could not start s1:\n" + OUTPUT)["lead"] == "Could not start s1:"
    assert failure.split(OUTPUT)["lead"] == ""
    widgets.warn(None, "Start s1", "Could not start s1:\n" + OUTPUT, details="the caller's own details", modal=False)
    box = shown[-1]
    assert box.error_label.text() == f"Session failed to start: {CAUSE}"
    assert box.text.toPlainText() == "Could not start s1:"
    assert box.details.toPlainText() == "the caller's own details"
    widgets.warn(None, "Start s1", "Could not start s1:\n\n" + OUTPUT, modal=False)
    box = shown[-1]
    assert box.text.toPlainText() == "Could not start s1:" and "privacy:" in box.details.toPlainText()
    text = ("Could not resume q1:\nsandbox-ai resume: q1 is stopped, its HOME kept\nWhy: Session failed to start: x\n"
            "  -> check the host\n")
    widgets.warn(None, "Resume q1", text, modal=False)
    assert shown[-1].text.toPlainText().splitlines() == [
        "Could not resume q1:", "q1 is stopped, its HOME kept", "  -> check the host"]


def test_the_structure_is_for_any_message_error_warnings_details(shown):
    widgets.warn(None, "Anything", "More about it.", details="the whole output", error="It did not work: x",
                 warnings=["a warning"])
    box = shown[-1]
    assert box.error_label.text() == "It did not work: x" and box.text.toPlainText() == "More about it."
    assert box.warning_label.text() == "a warning" and box.details.toPlainText() == "the whole output"
    widgets.warn(None, "Plain", "just text")
    assert not isinstance(shown[-1], widgets.MessageDialog)  # (a short message is the plain box, as before)


def test_the_theme_colours_the_error_and_the_warning_roles(qapp):
    sheet = theme.stylesheet()
    assert 'QLabel[role="notice-error"]' in sheet and 'QLabel[role="notice-warn"]' in sheet
    assert theme.color("bad") != theme.color("warn")


def test_the_new_text_is_in_every_language():
    for language in ("de", "fi", "pl"):
        assert i18n.text_in(language, "More warnings in the log: {count}", count=3) != \
            "More warnings in the log: 3"


def test_the_outcome_of_a_failed_resume_in_the_background_shows_the_structure(shown, qapp):
    from PySide6.QtWidgets import QWidget
    from sandbox_ai_app import ui
    page = QWidget()
    page.refresh_soon = lambda again=False: None
    ui.SandboxesPage.command_done(page, "Resume s1", (1, "", OUTPUT), None, quiet_success=False)
    box = shown[-1]
    assert box.error_label.text().startswith("Session failed to start: the firewall could not be set up")
    assert "no checkpoint" in box.warning_label.text() and "privacy:" not in box.warning_label.text()
    page.deleteLater()


def test_a_failed_start_is_news_with_its_own_words():
    from sandbox_ai_app import why_view
    record = {"ended_by": "start-failed", "ended": "2026-12-16T07:00:00Z"}
    assert why_view.news(record) and why_view.cause_words(record) == i18n.tr("the start failed")
    for language in ("de", "fi", "pl"):
        assert i18n.text_in(language, "the start failed") != "the start failed"
