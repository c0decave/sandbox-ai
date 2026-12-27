"""Approvals: "To allow the package in every run of the project: {command}" is the button's fix, not a command to
copy (dead-end audit r4 P7). Allow always… of a package guard's or secret guard's question stays pressable: asked
once, sandbox-ai's own allow-list command runs for the project of the run that asked, and the question is allowed
for this run."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import pages, widgets  # noqa: E402

from test_approvals_buttons import answers_to, env, fake_run, page, question, select  # noqa: E402,F401
from test_approvals_packages import YOUNG  # noqa: E402

SECRET = {"kind": "http", "method": "POST", "url": "https://example.org/upload", "rule": "secret",
          "ruleset": "secret-guard",
          "secret": {"host": "example.org", "found": [{"id": "github-token", "kind": "token", "label": "GitHub token",
                                                       "where": "body", "encoding": "plain"}],
                     "allow": "sandbox-ai secret-guard allow github-token@example.org"}}


def synchronous(function, *args, done=None, **kw):
    try:
        result, error = function(*args), None
    except Exception as exc:  # noqa: BLE001
        result, error = None, exc
    if done is not None:
        done(result, error)


@pytest.fixture
def asked(env, page, monkeypatch):  # noqa: F811
    directory = fake_run(env)
    question(directory, "1763500000-7-2", **YOUNG)
    question(directory, "1763500000-7-3", **SECRET)
    question(directory, "1763500000-7-4", **{**YOUNG, "package": {**YOUNG["package"], "allow": "rm -rf /"}})
    page.show()
    page.poll()
    page.ran = []
    monkeypatch.setattr(page.sai, "host_run", lambda host, *args, **kw: page.ran.append((host, *args)) or (0, "", ""))
    monkeypatch.setattr(pages, "background", synchronous)
    # (a sandbox-ai that keeps such an answer for the run at most: the guard's own allow-list is the way to "always")
    monkeypatch.setattr(page, "widest", lambda entry: "run")
    page.update_buttons()
    return page


@pytest.mark.parametrize("ident, words", [("1763500000-7-2", ("packages", "allow", "pypi:requests@2.32.0")),
                                          ("1763500000-7-3", ("secret-guard", "allow", "github-token@example.org"))])
def test_allow_always_of_a_guards_question_allows_it_for_the_project_then_for_the_run(asked, env, qapp, monkeypatch,  # noqa: F811
                                                                                      ident, words):
    page = asked  # noqa: F811
    calls = answers_to(page, monkeypatch)
    select(page, ident)
    button = page.allow_always_button
    assert button.isEnabled() and widgets.fix_of(button) is not None
    assert "sandbox-ai " not in button.toolTip() and widgets.FIX_HINT() in button.toolTip()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    for _ in range(4):
        qapp.processEvents()
    assert page.ran == [("local", *words, "--project", str(env / "project"))]
    assert any(" ".join(words[2:]) in text for _title, text, *_ in widgets.SHOWN), "asked once, what is allowed named"
    assert calls == [(ident, "allow", "run")]


def test_declined_nothing_is_allowed(asked, qapp, monkeypatch):
    page = asked  # noqa: F811
    calls = answers_to(page, monkeypatch)
    select(page, "1763500000-7-2")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.fix_of(page.allow_always_button)()
    assert page.ran == [] and calls == []


def test_a_command_that_is_not_the_guards_own_is_never_run(asked):
    page = asked  # noqa: F811
    select(page, "1763500000-7-4")
    assert not page.allow_always_button.isEnabled() and widgets.fix_of(page.allow_always_button) is None
    assert pages.guard_allow_argv("sandbox-ai packages allow pypi:requests@2.32.0") == [
        "packages", "allow", "pypi:requests@2.32.0"]
    for text in ("rm -rf /", "sandbox-ai packages allow pypi:x --project /", "sandbox-ai delete x", None, ""):
        assert pages.guard_allow_argv(text) is None
