"""The Teams page asks before its terminal opens, and the question is in the app's languages (the pages of
tests/test_secret_copy_app.py: the fake hosts, the recorded question)."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QDialog  # noqa: E402

from sandbox_ai_app import backend, i18n, secret_copy, team_page  # noqa: E402
from test_remote_chooser import host, rows, select  # noqa: E402,F401
from test_remote_paths import sai  # noqa: E402,F401
from test_secret_copy_app import found_for, question_recorded, run_now, sent_by, world  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_the_teams_page_asks_before_its_terminal_opens(qapp, sai, world, monkeypatch, question_recorded):
    """Start a team on lab with a member that uses the server melious: the question, the copy, then the terminal."""
    sent_by(sai, monkeypatch, world)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                        {"name": "lab", "kind": "ssh", "ssh": "a@192.0.2.1"}])
    monkeypatch.setattr(sai, "host_vpn_profiles", lambda host_: [])
    monkeypatch.setattr(sai, "team_start_argv", lambda host_, *a, **k: ["ssh", host_, "sandbox-ai", "team", "start"])
    opened = []
    page = team_page.TeamPage(sai, lambda argv, title, **kw: opened.append(argv))
    page.answer = "copy"
    monkeypatch.setattr(team_page, "background", run_now)
    page.hosts.set_host("lab")

    def start(dialog):
        dialog.name.setText("duo")
        dialog.members["codex"].setChecked(True)
        dialog.workspace.setText("/srv/w")
        dialog.accept()
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(team_page.StartDialog, "exec", start)
    monkeypatch.setattr(team_page.StartDialog, "member_settings",
                        lambda dialog: ({}, {"codex": {"--llm": "melious"}}))
    page.start()
    assert opened, "the terminal opened after the answer"
    assert world.sent[0] == ("secrets", "send", "melious_key", "lab", "--yes")
    [(title, text, keys)] = question_recorded
    assert title == "Copy these keys to lab?" and "--llm melious" in text
    page.deleteLater()


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_question_is_in_the_apps_languages(language):
    i18n.set_language(language)
    try:
        title, text, _ = secret_copy.question(found_for())
        assert title != "Copy these keys to lab?" and "lab" in title
        assert "{" not in text and "keeps none of these secrets" not in text and "- melious_key (--llm melious)" in text
        failed = "These keys were not copied to {host}:\n\n{list}\n\nStart anyway? The start then says what is missing."
        for key in ("Not copied", "Secrets missing on {host}", failed):
            assert i18n.text_in(language, key, host="x", list="y") != key.replace("{host}", "x").replace("{list}", "y")
    finally:
        i18n.set_language("en")
