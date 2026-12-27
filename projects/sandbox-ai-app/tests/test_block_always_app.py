"""Approvals review 2026-12-21 r3 M3/M4: the app offers "Block always" by sandbox-ai's one rule (approvals
block_refused) - names and addresses only, and only where the policy and the run's security mode keep answers
"always" - on the page and on a question's notification, where it was offered for every question (a dead button
for a push or a tool call, one the CLI's prompt said was capped in a high run)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from test_approvals_buttons import env, fake_run, page, question  # noqa: E402,F401  (fixtures)
from test_approvals_kind import CONNECT, PUSH  # noqa: E402


def notification_labels(page, key):
    class Window:
        approvals = page
        question_actions = __import__("sandbox_ai_app.ui", fromlist=["MainWindow"]).MainWindow.question_actions

        def open_question(self, key):
            pass

        def answer_question(self, *args, **kwargs):
            pass
    return [label for label, _ in Window().question_actions(key)]


@pytest.mark.parametrize("mode, offered", [(None, True), ({"name": "high", "approval_scope": "run"}, False),
                                           ({"name": "paranoid", "approval_scope": "once"}, False)])
def test_block_always_follows_the_security_mode(env, qapp, page, mode, offered):
    directory = fake_run(env, mode=mode)
    question(directory, "1763600000-9-1", **CONNECT)
    page.poll()
    key = next(iter(page.questions))
    entry = page.questions[key]
    assert (page.answer_rules(entry)["block"] is None) is offered
    assert ("Block always" in notification_labels(page, key)) is offered
    if not offered:
        assert "security mode" in page.answer_rules(entry)["block"]


def test_a_push_never_offers_block_always_on_its_notification(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-9-2", **PUSH)
    page.poll()
    key = next(iter(page.questions))
    assert "Block always" not in notification_labels(page, key)
