"""A push with privacy warnings, "Allow always" (user, 2026-12-02: pushes to certain Gits are always approved): the
Approvals page offers "Allow always" for a push question that names its repository and the rules of its warnings (as
sandbox-ai's approvals.push_entries says), the question's line says which warnings are new, Inspection › Remembered lists
what is remembered in words and forgets it entry by entry; the German texts."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages  # noqa: E402

from test_approvals_buttons import answers_to, env, fake_run, page, question, select  # noqa: E402,F401

REPO = "https://git.example.org/team/app"
ENTRIES = [f"push:hidden-unicode@{REPO}", f"push:password-in-url@{REPO}"]
PUSH = {"kind": "push", "url": f"{REPO}.git", "refs": ["refs/heads/main"], "message": "warnings",
        "category": "pushes", "push": {"repository": REPO, "ids": ["hidden-unicode", "password-in-url"],
                                        "remember": ENTRIES}}


def test_the_widest_answer_of_a_push_that_names_what_always_remembers_is_not_capped_by_its_kind(qapp):
    assert pages.local_widest("always", {}, PUSH, remembers=True) == "always"
    assert pages.local_widest("always", {}, PUSH) == "run"  # (a push that names nothing: for the run, as before)
    assert pages.local_widest("always", {}, {"kind": "push", "url": REPO}, remembers=False) == "run"
    # the administrator's policy and the run's security mode still cap it
    assert pages.local_widest("run", {}, PUSH, remembers=True) == "run"
    assert pages.local_widest("once", {}, PUSH, remembers=True) == "once"
    assert pages.local_widest("always", {"mode": {"approval_scope": "run"}}, PUSH, remembers=True) == "run"


def test_allow_always_is_offered_for_a_push_that_names_its_repository_and_rules(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763500000-7-1", **PUSH)
    question(directory, "1763500000-7-2", **{**PUSH, "push": {"repository": REPO, "ids": ["x"]}})  # (no entry named)
    page.poll()
    select(page, "1763500000-7-1")
    assert page.allow_button.isEnabled() and page.allow_run_button.isEnabled()
    assert page.allow_always_button.isEnabled(), page.allow_always_button.toolTip()
    calls = answers_to(page, monkeypatch)
    page.allow_always_button.click()
    assert wait(lambda: calls and not page.answers)
    assert calls == [("1763500000-7-1", "allow", "always")]
    select(page, "1763500000-7-2")
    assert not page.allow_always_button.isEnabled()
    assert "at most for this run" in page.allow_always_button.toolTip()


def test_allow_always_of_a_push_follows_the_mode_and_the_policy(env, qapp, page, monkeypatch):
    directory = fake_run(env, mode={"name": "high", "approval_scope": "run"})
    question(directory, "1763500000-8-1", **PUSH)
    page.poll()
    select(page, "1763500000-8-1")
    assert page.allow_run_button.isEnabled() and not page.allow_always_button.isEnabled()
    assert "security mode" in page.allow_always_button.toolTip()


def test_the_question_says_which_warnings_are_new_and_what_always_remembers(qapp):
    text = pages.describe(PUSH)
    assert text == f"push refs/heads/main to {REPO}.git despite privacy warnings"
    new = {**PUSH, "push": {**PUSH["push"], "new": ["hidden-unicode"]}}
    assert pages.describe(new) == (f"push refs/heads/main to {REPO}.git despite privacy warnings (new warnings, not "
                                   "covered by what is allowed always for this repository: hidden-unicode)")
    hostile = {**PUSH, "push": {"new": ["x\x1b[31m\nred", 7]}}
    assert pages.describe(hostile) == text  # (a list that is not all names: left out)
    hostile = {**PUSH, "push": {"new": ["x\x1b[31m\ny\u202e"]}}
    for char in ("\x1b", "\n", "\u202e"):
        assert char not in pages.describe(hostile)
    assert "remembers this repository and these warnings for the project" in pages.why_asked(PUSH)


def test_the_remembered_list_says_a_pushes_warnings_in_words_and_forgets_the_entry(env, qapp, page, monkeypatch):
    rows = backend.remembered_rows({"/srv/app": {"push_warnings": ENTRIES, "hosts": ["a.example"]}})
    assert rows == [("/srv/app", "a.example", "host"), ("/srv/app", ENTRIES[0], "push-warning"),
                    ("/srv/app", ENTRIES[1], "push-warning")]
    page.always_ready(page.always_token, rows, None)
    cells = [[page.always.item(row, column).text() for column in range(3)] for row in range(page.always.rowCount())]
    assert cells[1] == ["/srv/app", f"pushes to {REPO} with the warning hidden-unicode",
                        "allowed: a push to one repository with this warning"]
    assert cells[0][1] == "a.example"
    page.always.selectRow(1)
    assert pages.row_key(page.always, 1) == ("/srv/app", ENTRIES[0])  # (what Forget takes: the entry as it is)
    assert pages.remembered_text("push:x@https://h.example/a b", "push-warning") == "push:x@https://h.example/a b"
    assert pages.remembered_text("a.example", "host") == "a.example"
    assert pages.remembered_text("push:x\x1b[0m@https://h.example/a", "push-warning").count("\x1b") == 0


def test_german(qapp):
    i18n.set_language("de")
    try:
        assert pages.describe({**PUSH, "push": {**PUSH["push"], "new": ["hidden-unicode"]}}).endswith(
            "(neue Warnungen, nicht abgedeckt von dem, was für dieses Repository immer erlaubt ist: hidden-unicode)")
        assert pages.remembered_text(ENTRIES[0], "push-warning") == \
            f"Pushes nach {REPO} mit der Warnung hidden-unicode"
        assert "Immer erlauben merkt sich dieses Repository und diese Warnungen" in pages.why_asked(PUSH)
    finally:
        i18n.set_language("en")


def test_the_sandbox_ai_module_the_app_reads_names_the_same_questions(qapp):
    """The page's cap and sandbox-ai's agree (approvals.push_question: entries of the question's own repository)."""
    module = backend.SandboxAI().module("approvals")
    assert module.push_question(PUSH) is True
    assert module.push_question({**PUSH, "push": {**PUSH["push"], "remember": [ENTRIES[0], "push:x@https://other.example/a/b"]}}) is False
    assert module.push_question({**PUSH, "url": "https://git.example.org/team/other"}) is False
    assert json.loads(json.dumps(module.choices(PUSH, widest="always")[2]))["enabled"] is True
