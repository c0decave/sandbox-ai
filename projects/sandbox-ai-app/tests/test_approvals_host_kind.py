"""Pushes to one host without asking, on the Approvals page (user 2026-12-05: "push auf github fuer sandbox xyz immer
zu erlauben ohne nachfrage"): the All of this kind menu has a third answer for a push or a publishing write to a host
a decision can name - Allow pushes to HOST without asking (this project): the run's decision for that host and the
project file's --decide (sandbox-ai approvals allow ID --all-of-kind --host --keep) - also in the right-click menu and
the question's notification; not for a package, not where the policy keeps nothing for later starts; another host's
as it lists it; --decide's field keeps the decisions for one host."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import approvals_sections as A, backend, decide_field as DF, pages, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)
from test_approvals_kind import CONNECT, PUSH, YOUNG  # noqa: E402

HOST_TEXT = "Allow pushes to example.test without asking (this project)"
GITHUB = {**PUSH, "url": "https://github.com/octo/repo.git"}


def answers_to(page, monkeypatch):
    calls = []

    def answer(ident, decision, scope="once", name=False, all_of_kind=False, keep_host=False, open_only=False):
        calls.append((ident, decision, scope, all_of_kind, keep_host))
        return 0, "done", ""
    monkeypatch.setattr(page.sai, "answer", answer)
    return calls


def texts(page):
    return [a.text() for a in page.kind_button.menu().actions()]


def test_a_push_has_the_third_answer_with_its_host(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-1-1", **PUSH)
    page.poll()
    calls = answers_to(page, monkeypatch)
    select(page, "1763600000-1-1")
    assert texts(page) == ["Allow all of this kind in this run", "Deny all of this kind in this run", HOST_TEXT]
    action = page.kind_host_action
    assert action.isEnabled() and "pushes@example.test=allow" in action.toolTip()
    assert "project" in action.toolTip() and "Blocking findings" in action.toolTip()
    action.trigger()
    assert wait(lambda: calls and not page.answers)
    assert calls == [("1763600000-1-1", "allow", "run", True, True)]
    assert "every push to example.test" in page.message.text() and "later start" in page.message.text()
    assert widgets.SHOWN == [], "one click, no question first"


def test_no_third_answer_for_a_package_or_a_question_of_no_kind(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-2-1", **YOUNG)
    question(directory, "1763600000-2-2", **CONNECT)
    question(directory, "1763600000-2-3", **PUSH)
    page.poll()
    select(page, "1763600000-2-3")
    assert len(texts(page)) == 3
    select(page, "1763600000-2-1")
    assert texts(page) == ["Allow all of this kind in this run", "Deny all of this kind in this run"]
    select(page, "1763600000-2-2")
    assert len(texts(page)) == 2
    select(page, "1763600000-2-3")
    assert len(texts(page)) == 3


def test_a_policy_that_keeps_nothing_for_later_starts_holds_it_back(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-3-1", **PUSH)
    page.poll()
    page.max_scope = "run"
    select(page, "1763600000-3-1")
    assert not page.kind_host_action.isEnabled() and "cannot be kept" in page.kind_host_action.toolTip()
    assert page.kind_actions["kind-allow"].isEnabled()  # (the run's own decision is still given)
    page.max_scope = "once"
    page.update_buttons()
    assert not page.kind_host_action.isEnabled() and not page.kind_actions["kind-allow"].isEnabled()


def test_the_right_click_menu_and_the_notification_have_it(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-4-1", **GITHUB)
    page.poll()
    select(page, "1763600000-4-1")
    entries = [text.strip() for text, _ in widgets.menu_entries(widgets.menu_of(page.open))]
    assert "Allow pushes to github.com without asking (this project)" in entries

    class Window:
        approvals = page
        question_actions = __import__("sandbox_ai_app.ui", fromlist=["MainWindow"]).MainWindow.question_actions

        def open_question(self, key):
            pass
    key = next(iter(page.questions))
    labels = [label for label, _ in Window().question_actions(key)]
    assert "Allow pushes to github.com without asking (this project)" in labels


def test_another_hosts_question_keeps_the_host_answer_its_host_listed(env, qapp, page, wait, monkeypatch):
    choices = [{"decision": "allow", "scope": "run", "enabled": True, "category": "pushes"},
               {"decision": "deny", "scope": "run", "enabled": True, "category": "pushes"},
               {"decision": "allow", "scope": "run", "enabled": True, "category": "pushes@github.com",
                "host": "github.com", "keep": True, "why": "kept"},
               {"decision": "allow", "host": "BAD HOST", "keep": True}]
    remote = backend.RemoteQuestion("ct1", {"id": "1763600000-5-1", "run": "claude-r", "kind": "push",
                                            "question": "push", "max_scope": "run", "seconds_left": 40,
                                            "category": "pushes", "kind_choices": choices})
    assert [c.get("host") for c in remote["kind_choices"]] == [None, None, "github.com"]  # (at most three)
    assert page.sai.kind_host(remote) == "github.com"
    sent = []
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: sent.append((host, argv)) or (0, "", ""))
    entry = ("claude-r", remote, "ct1")
    page.questions[("ct1", "claude-r", "1763600000-5-1")] = entry
    assert pages.kind_host_refused(page, entry) is None
    page.answer("allow", "run", entry=entry, all_of_kind=True, keep_host=True)
    assert wait(lambda: sent)
    assert sent[0] == ("ct1", ["approvals", "allow", "1763600000-5-1", "--scope", "run", "--all-of-kind", "--host",
                               "--keep"])


def test_a_host_that_lists_no_host_answer_is_an_older_sandbox_ai(env, qapp, page):
    remote = backend.RemoteQuestion("ct1", {"id": "1763600000-6-1", "run": "claude-r", "kind": "push",
                                            "question": "push", "max_scope": "run", "seconds_left": 40,
                                            "category": "pushes", "kind_choices": [
                                                {"decision": "allow", "enabled": True},
                                                {"decision": "deny", "enabled": True}]})
    page.questions[("ct1", "claude-r", "1763600000-6-1")] = ("claude-r", remote, "ct1")
    assert page.sai.kind_host(remote) is None
    assert "host" in pages.kind_host_refused(page, ("claude-r", remote, "ct1")).lower()


def test_the_backend_sends_the_flags_and_refuses_them_where_they_mean_nothing(env, qapp, monkeypatch):
    sai = backend.SandboxAI()
    seen = []
    monkeypatch.setattr(sai, "call", lambda *args, timeout=None: seen.append(args) or (0, "", ""))
    assert sai.answer("1763600000-7-1", "allow", "run", all_of_kind=True, keep_host=True) == (0, "", "")
    assert seen[0][-2:] == ("--host", "--keep") and "--all-of-kind" in seen[0]
    assert sai.answer("1763600000-7-1", "allow", "run", keep_host=True)[0] == 2
    assert sai.answer("1763600000-7-1", "deny", "run", all_of_kind=True, keep_host=True)[0] == 2
    assert len(seen) == 1


def test_the_summary_line_and_the_field_know_the_host_decisions(qapp):
    decide = {"pushes": "ask", "pushes@github.com": "allow", "pushes@gitlab.com": "deny", "pushes@Bad Host": "allow",
              "pushes@x.example": "ask"}
    assert A.decide_words(decide) == "pushes to github.com allowed, pushes to gitlab.com refused"
    assert A.decide_line({"pushes@github.com": "allow"}) == \
        "  Decided without a question: pushes to github.com allowed"
    field = DF.DecideField()
    try:
        field.set_value(["pushes@github.com=allow", "young-packages=deny", "pushes@GitHub.com=deny", "pushes@bad host=allow"])
        assert field.value() == ["young-packages=deny", "pushes@github.com=deny"]
        assert "bad host" in field.note.text() and "github" not in field.note.text()
        field.boxes["pushes"].setCurrentIndex(1)
        assert field.value() == ["young-packages=deny", "pushes=allow", "pushes@github.com=deny"]
        field.set_value(["young-packages=allow"])
        assert field.value() == ["young-packages=allow"]
    finally:
        field.deleteLater()
    assert DF.read("pushes@github.com=ALLOW") == ("pushes@github.com", "allow")
    assert DF.read("pushes@10.0.0.1=deny") == ("pushes@10.0.0.1", "deny")
    for bad in ("pushes@=allow", "pushes@0.0.1=allow", "young-packages@github.com=allow", "pushes@a..b=allow",
                "pushes@github.com:443=allow", "pushes@github.com=maybe"):
        assert DF.read(bad) is None, bad
    assert DF.parse(["pushes@github.com=allow", "pushes=deny"]) == {"pushes": "deny"}
