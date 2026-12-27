"""The wizard's Review page: a launcher refusal that a fix lifts gets its fix as a button (direct-fix round 0.2.87, audit
G2: before, the page said "The launcher refuses: ... What fixes it (copy these lines), then start again" and nothing
more). Fix... asks the one question of fix_step, makes it on this machine, then the launcher checks again."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets, wizard as W  # noqa: E402
from test_fix_step_resume import BUILD, TITLE  # noqa: E402
from test_wizard import wizard  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

REFUSAL = ("the image of claude is not built\n\nWhat fixes it (copy these lines), then start again:\n"
           "  sandbox-ai build claude")


def at_once(function, *args, owner=None, done=None, **kw):
    try:
        result, error = function(*args), None
    except Exception as exc:  # noqa: BLE001
        result, error = None, exc
    if done is not None:
        done(result, error)


def test_a_refusal_a_fix_lifts_gets_a_fix_button_that_makes_it_and_checks_again(wizard, monkeypatch):  # noqa: F811
    sai, page = wizard.sai, wizard.review_page
    plan, read, ran, checks = [dict(BUILD)], [], [], []
    monkeypatch.setattr(W, "background", at_once)
    monkeypatch.setattr(sai, "host_fix_plan", lambda host, agent, argv: read.append((host, agent)) or
                        {"fixes": list(plan), "questions": "all", "mode": "medium"})

    def host_run(host, *args, **kw):
        ran.append((host, args))
        plan.clear()
        return 0, "", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "fix_questions", lambda: "all")
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    monkeypatch.setattr(sai, "dry_run", lambda agent, argv: checks.append(agent) or
                        ((None, REFUSAL) if plan else ({"ok": True}, "")))
    page.initializePage()
    assert page.verdict_ok is False and not page.fix_button.isHidden()
    assert "the image of claude is not built" in page.verdict.text()
    assert "copy these lines" not in page.verdict.text(), "the fix is the button, not a command to copy"
    assert read and read[0][0] == "local"
    page.fix_button.click()
    assert ("local", ("build", "claude")) in ran
    assert page.verdict_ok is True and page.fix_button.isHidden() and len(checks) == 2, "checked again"
    assert any(title == TITLE for title, _text, _ in widgets.SHOWN)


def test_a_refusal_nothing_lifts_has_no_button(wizard, monkeypatch):  # noqa: F811
    sai, page = wizard.sai, wizard.review_page
    monkeypatch.setattr(W, "background", at_once)
    monkeypatch.setattr(sai, "host_fix_plan", lambda host, agent, argv: {"fixes": [], "questions": "all"})
    monkeypatch.setattr(sai, "dry_run", lambda agent, argv: (None, "--dns is not allowed in this mode"))
    page.initializePage()
    assert page.verdict_ok is False and page.fix_button.isHidden()
    assert "--dns is not allowed" in page.verdict.text()
