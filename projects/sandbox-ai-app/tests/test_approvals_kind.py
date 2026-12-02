"""One answer for a whole kind (sandbox-ai approvals allow|deny ID --all-of-kind; user 2026-11-30: "wenn 100 pakete
runtergeladen werden, muss man staendig ablehnen oder bestaetigen"): the Approvals page's All of this kind button (a
menu: Allow all of this kind in this run, Deny all of this kind in this run), the table's right-click menu and a
question's notification - each one click, for a question the guard says is of a kind (young-packages, new-packages,
pushes), never for a known malicious package, off under a policy that approves once, another host's as it lists it."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, pages, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)

YOUNG = {"kind": "http", "method": "GET", "url": "https://registry.npmjs.org/y/-/y-1.0.0.tgz", "rule": "min-age",
         "ruleset": "package-guard", "category": "young-packages", "reason": "package guard: npm y 1.0.0 is young",
         "package": {"ecosystem": "npm", "name": "y", "version": "1.0.0", "age_days": 2}}
MALICIOUS = {**YOUNG, "rule": "malicious", "package": {"ecosystem": "npm", "name": "e", "version": "1", "malicious": "MAL-1"}}
PUSH = {"kind": "push", "url": "https://example.test/r.git", "refs": ["refs/heads/x"], "message": "warnings",
        "category": "pushes"}
CONNECT = {"kind": "connect", "destination": "192.0.2.7:8443", "address": "192.0.2.7", "port": 8443}


def answers_to(page, monkeypatch):
    calls = []

    def answer(ident, decision, scope="once", name=False, all_of_kind=False):
        calls.append((ident, decision, scope, all_of_kind))
        return 0, "done", ""
    monkeypatch.setattr(page.sai, "answer", answer)
    return calls


def test_all_of_this_kind_answers_the_whole_kind_with_one_click(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-1-1", **YOUNG)
    page.poll()
    calls = answers_to(page, monkeypatch)
    select(page, "1763600000-1-1")
    button = page.kind_button
    assert button.text() == "All of this kind" and button.isEnabled()
    assert [a.text() for a in button.menu().actions()] == ["Allow all of this kind in this run",
                                                           "Deny all of this kind in this run"]
    assert all(a.isEnabled() for a in button.menu().actions())
    assert "without a question" in button.toolTip() and "recorded" in button.toolTip()
    page.kind_actions["kind-allow"].trigger()
    assert wait(lambda: calls and not page.answers)
    assert calls == [("1763600000-1-1", "allow", "run", True)]
    assert "every question of this kind" in page.message.text()
    assert widgets.SHOWN == [], "one click, no question first"
    assert not page.undoable, "the run's decision for the kind is not taken back by Undo"


def test_deny_all_of_this_kind(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-2-1", **PUSH)
    page.poll()
    calls = answers_to(page, monkeypatch)
    select(page, "1763600000-2-1")
    page.kind_actions["kind-deny"].trigger()
    assert wait(lambda: calls and not page.answers)
    assert calls == [("1763600000-2-1", "deny", "run", True)]


def test_not_offered_for_a_malicious_package_or_a_question_of_no_kind(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-3-1", **MALICIOUS)
    question(directory, "1763600000-3-2", **CONNECT)
    page.poll()
    select(page, "1763600000-3-1")
    assert not page.kind_button.isEnabled() and "malicious" in page.kind_button.toolTip()
    assert not any(a.isEnabled() for a in page.kind_actions.values())
    select(page, "1763600000-3-2")
    assert not page.kind_button.isEnabled() and "young package" in page.kind_button.toolTip()


def test_the_policy_that_approves_once_holds_back_the_allow(env, qapp, page, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-4-1", **YOUNG)
    page.poll()
    page.max_scope = "once"
    select(page, "1763600000-4-1")
    assert not page.kind_actions["kind-allow"].isEnabled() and page.kind_actions["kind-deny"].isEnabled()
    assert "administrator's policy" in page.kind_actions["kind-allow"].toolTip()


def test_the_right_click_menu_has_it(env, qapp, page, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-5-1", **YOUNG)
    page.poll()
    select(page, "1763600000-5-1")
    texts = [text.strip() for text, _ in widgets.menu_entries(widgets.menu_of(page.open))]
    assert "Allow all of this kind in this run" in texts and "Deny all of this kind in this run" in texts


def test_another_hosts_question_keeps_the_buttons_its_host_listed(env, qapp, page, wait, monkeypatch):
    choices = [{"decision": "allow", "scope": "run", "enabled": True, "category": "young-packages"},
               {"decision": "deny", "scope": "run", "enabled": True, "category": "young-packages"},
               {"decision": "weird", "scope": "run", "enabled": True}, "not a dict"]
    remote = backend.RemoteQuestion("ct1", {"id": "1763600000-6-1", "run": "claude-r", "kind": "http",
                                            "question": "download npm y", "max_scope": "run", "seconds_left": 40,
                                            "category": "young-packages", "kind_choices": choices})
    assert remote["category"] == "young-packages"
    assert [c["decision"] for c in remote["kind_choices"]] == ["allow", "deny"]
    plain = backend.RemoteQuestion("ct1", {"id": "1763600000-6-2", "kind": "http", "question": "x",
                                           "category": "something else", "kind_choices": "no"})
    assert "category" not in plain and "kind_choices" not in plain
    sent = []
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: sent.append((host, argv)) or (0, "done", ""))
    page.questions[("ct1", "claude-r", "1763600000-6-1")] = ("claude-r", remote, "ct1")
    page.answer("allow", "run", entry=("claude-r", remote, "ct1"), all_of_kind=True)
    assert wait(lambda: sent)
    assert sent[0] == ("ct1", ["approvals", "allow", "1763600000-6-1", "--scope", "run", "--all-of-kind"])


def test_the_notification_offers_the_kind(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-7-1", **YOUNG)
    question(directory, "1763600000-7-2", **CONNECT)
    page.poll()

    class Window:
        approvals = page
        question_actions = __import__("sandbox_ai_app.ui", fromlist=["MainWindow"]).MainWindow.question_actions

        def open_question(self, key):
            pass

        def answer_question(self, key, decision, scope, name=False, all_of_kind=False):
            pass
    keys = {key[2]: key for key in page.questions}
    labels = [label for label, _ in Window().question_actions(keys["1763600000-7-1"])]
    assert "Allow all of this kind" in labels and "Deny all of this kind" in labels
    other = [label for label, _ in Window().question_actions(keys["1763600000-7-2"])]
    assert "Allow all of this kind" not in other


def test_the_backend_sends_the_flag_and_refuses_it_where_it_means_nothing(env, qapp, monkeypatch):
    sai = backend.SandboxAI()
    seen = []
    monkeypatch.setattr(sai, "call", lambda *args, timeout=None: seen.append(args) or (0, "", ""))
    assert sai.answer("1763600000-8-1", "allow", "run", all_of_kind=True) == (0, "", "")
    assert seen[0][:5] == ("approvals", "allow", "1763600000-8-1", "--scope", "run") and "--all-of-kind" in seen[0]
    assert sai.answer("1763600000-8-1", "allow", "always", all_of_kind=True)[0] == 2
    assert sai.answer("1763600000-8-1", "ask-again", "run", all_of_kind=True)[0] == 2
    assert sai.answer("1763600000-8-1", "allow", "run", name=True, all_of_kind=True)[0] == 2


def test_allowed_now_says_the_decisions_of_the_run(qapp):
    """net show's "decide": what the running sandbox passes or refuses without a question, in the summary line."""
    from sandbox_ai_app import approvals_sections as A
    assert A.decide_line(None) == "" and A.decide_line({}) == "" and A.decide_line("pushes=allow") == ""
    line = A.decide_line({"young-packages": "allow", "pushes": "deny", "new-packages": "ask", "other": "allow",
                          "bad": 5})
    assert line == "  Decided without a question: young packages allowed, pushes refused"


def test_the_sandboxes_row_says_what_the_start_decides(qapp):
    from types import SimpleNamespace
    from sandbox_ai_app import ui
    stub = SimpleNamespace(stale=lambda i: None, is_asking=lambda i: False, mine=lambda i: False, remote_seen={},
                           ended_time=lambda i: "")
    start = backend.Instance("run", "run:web", "web", run="web", project="/w", agent="claude", backend="podman",
                             started="", state="running", proxy=True,
                             record={"decide": {"young-packages": "allow", "pushes": "deny", "new-packages": "ask"}})
    assert "decided at its start: young packages allowed, pushes refused" in \
        ui.SandboxesPage.start_row(stub, start)["cells"][6]
    start.record = {}
    assert "decided" not in ui.SandboxesPage.start_row(stub, start)["cells"][6]
