"""The Approvals page by sandbox (user 2026-12-12: "bei Freigaben sollte man nicht nur nach Host, sondern auch nach
Sandbox auswaehlen koennen, z.B. wenn man alles freigeben oder alles blockieren will"):

- a second chooser, Sandbox, beside the host's: all, or one sandbox of the host - those that run first, a line, then those
  that ended and left answers; it filters the open questions, the answered tabs and what was refused without a question,
  and the Inspection header (Allowed now) follows it; its choice is kept per host and a sandbox that is gone drops out;
- the four buttons below the answers act on what is chosen: Allow all open questions… (asked first) and Deny all open
  questions are `sandbox-ai approvals allow|deny --all [--run RUN] --scope S` (this machine's, or another host's over SSH:
  an older one is told to update); Block everything new and Ask again about it are `approvals kinds RUN KIND=deny|ask`;
  each says how many it did, takes Undo where it can, and is in the right-click menu too;
- polling changes nothing on the page while nothing changed."""
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import approvals_sections as A, backend, pages, widgets  # noqa: E402
from test_approvals_allowed_tab import BASE, answer, ask, choose, env, fake_run, page, shown_ids  # noqa: E402,F401
from test_approvals_ended_rows import ended_run  # noqa: E402

LOCAL = "local"
CANARY = {"kind": "canary", "canary": "aws-keys", "summary": "a decoy file was read: ~/.aws/credentials"}
BROWSER = {"kind": "browser", "url": "https://example.org/login"}


def ident(n, m=1):
    return f"{BASE + n}-9-{m}"


def two_runs(env, page):
    """Two sandboxes that run, each with two open connection questions."""
    one, two = fake_run(env, "a-run"), fake_run(env, "b-run")
    now = int(time.time())
    for n, directory in ((1, one), (2, two)):
        ask(directory, ident(n, 1), now - 30, address=f"192.0.2.{n}0", destination=f"192.0.2.{n}0:8443")
        ask(directory, ident(n, 2), now - 20, address=f"192.0.2.{n}1", destination=f"192.0.2.{n}1:8443")
    page.poll()
    return one, two


def entries_of(page):
    """[(text, data)] of the Sandbox chooser's items."""
    combo = page.sandbox_filter
    return [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]


def pick(page, key):
    """The human chooses the sandbox KEY ((host, run); None: all)."""
    combo = page.sandbox_filter
    index = next(i for i in range(combo.count()) if combo.itemData(i) == key)
    combo.setCurrentIndex(index)
    page.sandbox_chosen()


def listed_remote(page, host, *items):
    page.remote[host] = backend.remote_questions(host, list(items), page.sai.question_id)
    page.remote_seen[host] = time.monotonic()
    page.show_all()


# -- the chooser --


def test_the_chooser_lists_the_sandboxes_that_run_and_filters_the_questions(env, qapp, page):
    two_runs(env, page)
    keys = [data for _, data in entries_of(page)]
    assert keys == [None, (LOCAL, "a-run"), (LOCAL, "b-run")]
    assert entries_of(page)[0][0] == "All sandboxes"
    assert page.state_tabs.tabText(0) == "Open (4)"
    assert sorted(shown_ids(page)) == sorted([ident(1, 1), ident(1, 2), ident(2, 1), ident(2, 2)])
    pick(page, (LOCAL, "b-run"))
    assert sorted(shown_ids(page)) == [ident(2, 1), ident(2, 2)]
    assert page.state_tabs.tabText(0) == "Open (2)"
    pick(page, None)
    assert len(shown_ids(page)) == 4


def test_it_filters_the_answered_tabs_and_what_was_refused_without_a_question(env, qapp, page):
    one, two = two_runs(env, page)
    now = int(time.time())
    answer(one, ident(3), now - 90, now - 80, decision="allow", scope="run")
    answer(two, ident(4), now - 90, now - 70, decision="deny", scope="run")
    page.blocked.entries = [
        {"time": "2026-12-12T10:00:00Z", "run": "a-run", "kind": "network", "what": "evil.example:443", "source": "x",
         "why": "not allowed"},
        {"time": "2026-12-12T10:00:01Z", "run": "b-run", "kind": "network", "what": "other.example:443", "source": "y",
         "why": "not allowed"}]
    page.poll()
    page.show_all()
    pick(page, (LOCAL, "a-run"))
    choose(page, "allowed")
    assert shown_ids(page) == [ident(3)]
    choose(page, "refused")
    assert [page.open.item(r, 2).text() for r in range(page.open.rowCount())] == ["evil.example:443"]
    choose(page, "all")
    assert len(shown_ids(page)) == 2 + 1 + 1  # its two open ones, its answer and its refusal
    pick(page, (LOCAL, "b-run"))
    choose(page, "refused")
    assert ident(4) in shown_ids(page) and page.open.rowCount() == 2  # its own deny, and what it was refused
    pick(page, None)
    choose(page, "all")
    assert page.open.rowCount() == 4 + 2 + 2


def test_the_inspection_header_follows_the_chooser_and_the_chooser_follows_the_header(env, qapp, page):
    two_runs(env, page)
    pick(page, (LOCAL, "b-run"))
    assert page.header.run() == "b-run"
    pick(page, None)
    assert page.header.run() == A.ALL
    page.header.choice.setCurrentIndex(page.header.choice.findData("a-run"))
    page.header.changed.emit()
    assert page.chosen_sandbox() == (LOCAL, "a-run") and len(shown_ids(page)) == 2
    page.header.choice.setCurrentIndex(0)  # the active tab's: no choice of a sandbox
    page.header.changed.emit()
    assert page.chosen_sandbox() == (LOCAL, "a-run")


def test_the_choice_is_kept_per_host_and_a_sandbox_that_ended_drops_out(env, qapp, page):
    one, two = two_runs(env, page)
    page.host_filter.setCurrentIndex(page.host_filter.findData(LOCAL))
    page.show_all()
    pick(page, (LOCAL, "b-run"))
    listed_remote(page, "ct1", {"id": "9-1-1", "run": "claude-r", "sandbox": "claude-r", "kind": "dns",
                                "question": "look up files.example.org", "max_scope": "always", "seconds_left": 40,
                                "timeout": 60})
    page.fill_hosts(["ct1"])
    page.host_filter.setCurrentIndex(page.host_filter.findData("ct1"))
    page.show_all()
    assert [data for _, data in entries_of(page)] == [None, ("ct1", "claude-r")]
    pick(page, ("ct1", "claude-r"))
    assert shown_ids(page) == ["9-1-1"]
    page.host_filter.setCurrentIndex(page.host_filter.findData(LOCAL))
    page.show_all()
    assert page.chosen_sandbox() == (LOCAL, "b-run"), "this machine's choice, as it was left"
    page.host_filter.setCurrentIndex(page.host_filter.findData("ct1"))
    page.show_all()
    assert page.chosen_sandbox() == ("ct1", "claude-r")
    page.host_filter.setCurrentIndex(page.host_filter.findData(LOCAL))
    page.show_all()
    # the sandbox ends: it is no longer listed, its choice is All sandboxes
    import shutil
    shutil.rmtree(two.parent)
    page.poll()
    assert [data for _, data in entries_of(page)] == [None, (LOCAL, "a-run")]
    assert page.chosen_sandbox() is None and len(shown_ids(page)) == 2
    assert LOCAL not in page.sandbox_memory


def test_the_sandboxes_that_ended_and_left_answers_come_below_a_line(env, qapp, page):
    two_runs(env, page)
    ended_run(env, page, "old-session")
    page.poll()
    entries = entries_of(page)
    assert [data for _, data in entries][:3] == [None, (LOCAL, "a-run"), (LOCAL, "b-run")]
    assert widgets.is_separator(page.sandbox_filter, 3) and entries[3][1] is None  # (insertSeparator)
    assert entries[4][1] == (LOCAL, "old-session") and "old-session" in entries[4][0]
    pick(page, (LOCAL, "old-session"))
    choose(page, "all")
    assert len(shown_ids(page)) == 2
    choose(page, "open")
    assert shown_ids(page) == []


def test_a_question_chosen_from_its_notification_is_shown_whatever_sandbox_was_chosen(env, qapp, page):
    two_runs(env, page)
    pick(page, (LOCAL, "a-run"))
    assert page.select_question((LOCAL, "b-run", ident(2, 1)))
    assert page.chosen_sandbox() is None
    assert ident(2, 1) in shown_ids(page)


def test_the_remote_hosts_starts_that_ask_nothing_yet_are_listed_too(env, qapp, page):
    page.fill_hosts(["ct1"])
    page.header.set_remote({"ct1": [("coding-101", {"agent": "claude", "workspace": "/srv/p"})]})
    page.host_filter.setCurrentIndex(page.host_filter.findData("ct1"))
    page.show_all()
    assert [data for _, data in entries_of(page)] == [None, ("ct1", "coding-101")]
    assert page.bulk_target() == ("ct1", None)
    pick(page, ("ct1", "coding-101"))
    assert page.header.run() == "ct1:coding-101", "Allowed now reads it there"


def test_polling_does_not_fill_the_chooser_or_the_table_again(env, qapp, page):
    two_runs(env, page)
    pick(page, (LOCAL, "a-run"))
    refills = []
    page.sandbox_filter.model().rowsRemoved.connect(lambda *a: refills.append("combo"))
    page.open.model().rowsRemoved.connect(lambda *a: refills.append("table"))
    tips = []
    for button in page.bulk_buttons:
        button.installEventFilter(_Counter(tips))
    for _ in range(4):
        page.poll()
        page.show_all()
        qapp.processEvents()
    assert refills == [] and tips == []


def test_a_question_of_another_sandbox_changes_nothing_of_the_sandbox_chosen(env, qapp, page):
    one, two = two_runs(env, page)
    pick(page, (LOCAL, "a-run"))
    page.open.selectRow(0)
    chosen = shown_ids(page)[0]
    refills = []
    page.open.model().rowsRemoved.connect(lambda *a: refills.append("table"))
    page.sandbox_filter.model().rowsRemoved.connect(lambda *a: refills.append("combo"))
    ask(two, ident(7), int(time.time()) - 5, address="192.0.2.77", destination="192.0.2.77:8443")
    page.poll()
    assert page.chosen_sandbox() == (LOCAL, "a-run") and len(shown_ids(page)) == 2
    assert pages.row_key(page.open, page.open.selectedIndexes()[0].row())[2] == chosen, "the selected row stays"
    assert refills == [], "its table and the chooser are not filled again for a question of another sandbox"
    assert page.state_tabs.tabText(0) == "Open (2)"
    # (and the new one is found under All sandboxes: counted, announced and offered as before)
    assert ident(7) in {key[2] for key in page.questions}
    pick(page, None)
    assert ident(7) in shown_ids(page)


class _Counter(QtWidgets.QWidget):
    """Counts the tooltip changes (a ToolTipChange: every set of a tooltip, changed or not) of what it watches."""

    def __init__(self, found):
        super().__init__()
        self.found = found

    def eventFilter(self, _watched, event):  # noqa: N802
        if event.type() == event.Type.ToolTipChange:
            self.found.append("tooltip")
        return False


# -- the buttons: Allow all and Deny all --


class Fake:
    """sandbox-ai's answers for a page: every call recorded, a report as `approvals allow|deny --all --json` says it."""

    def __init__(self, page, monkeypatch):
        self.calls = []
        self.page = page
        monkeypatch.setattr(page.sai, "answer_all", self.answer_all)
        monkeypatch.setattr(page.sai, "block_new", self.block_new)

    def answer_all(self, decision, scope=None, run=None, host=LOCAL, ids=None):
        self.calls.append(("answer_all", decision, scope, run, host))
        self.ids = ids  # (the questions the human was shown: an allow names them, a deny does not)
        entries = self.page.bulk_entries(decision)
        questions = [{"id": q["id"], "sandbox": r, "kind": q["kind"], "scope": scope or "once", "question": ""}
                     for r, q, h in entries]
        return 0, json.dumps({"decision": decision, "scope": scope, "answered": len(questions), "questions": questions,
                              "skipped": [], "failed": []}), ""

    def block_new(self, run, on=True, host=LOCAL):
        self.calls.append(("block_new", run, on, host))
        return 0, json.dumps({"decide": {}, "answered": 2 if on else 0}), ""


def test_allow_all_asks_first_names_the_count_and_runs_the_command_for_the_sandbox(env, qapp, page, wait, monkeypatch):
    two_runs(env, page)
    fake = Fake(page, monkeypatch)
    pick(page, (LOCAL, "a-run"))
    action = page.bulk_actions[("allow", "run")]
    assert action.isEnabled() and "2" in action.toolTip()
    assert "approvals allow --all" in page.bulk_allow_button.toolTip() and "Asked first" in page.bulk_allow_button.toolTip()
    action.trigger()
    assert wait(lambda: fake.calls and not page.bulk_busy)
    assert fake.calls == [("answer_all", "allow", "run", "a-run", LOCAL)]
    assert fake.ids and len(fake.ids) == 2 and all(isinstance(i, str) for i in fake.ids), \
        "an allow names the questions that were shown: one that came in after the dialog is not answered"
    title, text, _ = widgets.SHOWN[-1]
    assert "a-run" in title and "Allow the 2 open questions of a-run" in text and "- for this run?" in text
    assert "connect to 192.0.2.10:8443" in text, "the questions it allows are listed"
    assert page.message.text().startswith("Open questions allowed for this run: 2, a-run")
    assert not page.undo_button.isHidden() and len(page.undoable) == 2


def test_allow_all_names_the_questions_the_dialog_listed_so_a_later_one_is_not_answered_unseen(
        env, qapp, page, wait, monkeypatch):
    """Review 0.2.78 (d): the sandbox decides when it asks - a question that arrives while the dialog is read is not in
    its list and must stay open: the command gets the ids of the listed ones (--only)."""
    two_runs(env, page)
    fake = Fake(page, monkeypatch)
    pick(page, (LOCAL, "a-run"))
    listed = sorted(str(q["id"]) for _, q, _ in page.bulk_entries("allow"))
    assert len(listed) == 2
    page.bulk_actions[("allow", "run")].trigger()
    assert wait(lambda: fake.calls and not page.bulk_busy)
    assert sorted(fake.ids) == listed


def test_the_backend_sends_the_ids_as_only(env, qapp, page, monkeypatch):
    sai = page.sai
    called = []
    monkeypatch.setattr(sai, "call", lambda *a, **k: called.append(list(a)) or (0, "{}", ""))
    sai.answer_all("allow", "run", run="a-run", ids=["9-1-2", "9-1-1"])
    assert called == [["approvals", "allow", "--all", "--run", "a-run", "--scope", "run", "--only", "9-1-2,9-1-1",
                       "--json"]]
    assert sai.answer_all("allow", "run", ids=["--scope"])[0] == 2 and sai.answer_all("deny", None, ids=["a b"])[0] == 2
    assert "--only" in backend.ANSWER_OPTIONS  # (an older host is told to update, not shown "unrecognized arguments")


def test_allow_all_answers_nothing_when_the_human_says_no(env, qapp, page, monkeypatch):
    two_runs(env, page)
    fake = Fake(page, monkeypatch)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    pick(page, (LOCAL, "a-run"))
    page.bulk_actions[("allow", "once")].trigger()
    assert fake.calls == [] and not page.bulk_busy


def test_with_all_sandboxes_of_the_host_chosen_it_acts_on_every_one_of_that_host(env, qapp, page, wait, monkeypatch):
    two_runs(env, page)
    fake = Fake(page, monkeypatch)
    assert not page.bulk_allow_button.isEnabled(), "every host's sandboxes at once is not offered"
    assert "Choose a host or a sandbox" in page.bulk_allow_button.toolTip()
    assert not page.bulk_deny_button.isEnabled() and not page.block_new_button.isEnabled()
    page.host_filter.setCurrentIndex(page.host_filter.findData(LOCAL))
    page.show_all()
    assert page.bulk_allow_button.isEnabled() and page.bulk_deny_button.isEnabled()
    page.bulk_actions[("allow", "once")].trigger()
    assert wait(lambda: fake.calls and not page.bulk_busy)
    assert fake.calls == [("answer_all", "allow", "once", None, LOCAL)]
    assert "Allow the 4 open questions of every sandbox on this machine - once?" in widgets.SHOWN[-1][1]
    assert page.message.text().startswith("Open questions allowed once: 4, every sandbox on this machine")


def test_deny_all_is_one_click_and_the_scope_is_the_menus(env, qapp, page, wait, monkeypatch):
    two_runs(env, page)
    fake = Fake(page, monkeypatch)
    pick(page, (LOCAL, "b-run"))
    assert [a.text() for a in page.bulk_deny_button.menu().actions()] == ["Deny all for this run", "Deny all once",
                                                                         "Block all always"]
    for scope, words in (("run", "for this run"), ("once", "once"), ("always", "always")):
        fake.calls.clear()
        page.bulk_actions[("deny", scope)].trigger()
        assert wait(lambda: fake.calls and not page.bulk_busy)
        assert fake.calls == [("answer_all", "deny", scope, "b-run", LOCAL)]
        assert page.message.text().startswith(f"Open questions refused {words}: 2, b-run")
    assert widgets.SHOWN == [], "bulk tightening needs no question first"


def test_a_canary_a_page_and_a_malicious_package_are_left_out_of_allow_all(env, qapp, page, wait, monkeypatch):
    one, _ = two_runs(env, page)
    now = int(time.time())
    ask(one, ident(5), now - 10, **CANARY)
    ask(one, ident(6), now - 10, **BROWSER)
    page.poll()
    pick(page, (LOCAL, "a-run"))
    assert len(page.bulk_entries("allow")) == 2 and len(page.bulk_entries("deny")) == 4
    fake = Fake(page, monkeypatch)
    page.bulk_actions[("allow", "once")].trigger()
    assert wait(lambda: fake.calls and not page.bulk_busy)
    assert "Allow the 2 open questions" in widgets.SHOWN[-1][1]


def test_the_scopes_follow_the_policy_and_say_why_not(env, qapp, page):
    two_runs(env, page)
    pick(page, (LOCAL, "a-run"))
    assert all(page.bulk_actions[("allow", s)].isEnabled() for s in ("once", "run", "always"))
    page.max_scope = "run"
    page.update_buttons()
    assert page.bulk_actions[("allow", "run")].isEnabled() and not page.bulk_actions[("allow", "always")].isEnabled()
    assert "administrator's policy" in page.bulk_actions[("allow", "always")].toolTip()
    page.max_scope = "once"
    page.update_buttons()
    assert not page.bulk_actions[("allow", "run")].isEnabled() and page.bulk_actions[("allow", "once")].isEnabled()
    assert all(page.bulk_actions[("deny", s)].isEnabled() for s in ("once", "run", "always")), "a deny is never capped"


def test_nothing_open_disables_both_and_says_so(env, qapp, page):
    fake_run(env, "quiet-run")
    page.poll()
    pick(page, (LOCAL, "quiet-run"))
    assert not page.bulk_allow_button.isEnabled() and not page.bulk_deny_button.isEnabled()
    assert "Nothing there can be allowed all at once" in page.bulk_allow_button.toolTip()
    assert "No question is open there" in page.bulk_deny_button.toolTip()
    assert page.block_new_button.isEnabled(), "the sandbox runs: what is new can be blocked"


def test_a_failed_answer_is_said_with_its_count_and_why(env, qapp, page, wait, monkeypatch):
    two_runs(env, page)
    pick(page, (LOCAL, "a-run"))

    def partly(decision, scope=None, run=None, host=LOCAL, ids=None):
        report = {"decision": decision, "scope": scope, "answered": 1, "skipped": [{"id": "x", "sandbox": "a-run",
                  "kind": "canary", "why": "left"}], "failed": [{"id": "y", "sandbox": "a-run", "kind": "connect",
                  "error": "no way"}], "questions": [{"id": ident(1, 1), "sandbox": "a-run", "kind": "connect",
                                                      "scope": "once"}]}
        return 1, json.dumps(report), ""
    monkeypatch.setattr(page.sai, "answer_all", partly)
    page.bulk_actions[("deny", "run")].trigger()
    assert wait(lambda: not page.bulk_busy)
    text = page.message.text()
    assert "refused for this run: 1, a-run" in text and "Left to you: 1" in text and "Not answered: 1 (no way)" in text


def test_a_refusal_without_a_report_is_said(env, qapp, page, wait, monkeypatch):
    two_runs(env, page)
    pick(page, (LOCAL, "a-run"))
    monkeypatch.setattr(page.sai, "answer_all", lambda *a, **k: (1, "", "sandbox-ai approvals: no way"))
    page.bulk_actions[("deny", "run")].trigger()
    assert wait(lambda: not page.bulk_busy)
    assert page.message.text() == "Not answered: sandbox-ai approvals: no way"


def test_undo_takes_a_bulk_answer_back_with_ask_again(env, qapp, page, wait, monkeypatch):
    two_runs(env, page)
    fake = Fake(page, monkeypatch)
    pick(page, (LOCAL, "a-run"))
    page.bulk_actions[("deny", "run")].trigger()
    assert wait(lambda: fake.calls and not page.bulk_busy)
    taken = []
    monkeypatch.setattr(page, "change", lambda entry, action, scope=None, undoing=False: taken.append(
        (entry[1]["id"], action)) or True)
    page.undo()
    assert sorted(taken) == [(ident(1, 1), "ask-again"), (ident(1, 2), "ask-again")]


# -- Block everything new, Ask again --


def test_block_everything_new_is_the_kinds_decision_of_every_sandbox_that_runs(env, qapp, page, wait, monkeypatch):
    two_runs(env, page)
    fake = Fake(page, monkeypatch)
    assert "approvals kinds RUN young-packages=deny new-packages=deny pushes=deny" in page.block_new_button.toolTip() \
        or not page.block_new_button.isEnabled()
    pick(page, (LOCAL, "a-run"))
    assert "approvals kinds RUN young-packages=deny new-packages=deny pushes=deny" in page.block_new_button.toolTip()
    assert "still asked about one by one" in page.block_new_button.toolTip()
    page.block_new_button.click()
    assert wait(lambda: fake.calls and not page.bulk_busy)
    assert fake.calls == [("block_new", "a-run", True, LOCAL)]
    assert "Everything new is refused" in page.message.text() and "refused now: 2" in page.message.text()
    fake.calls.clear()
    page.host_filter.setCurrentIndex(page.host_filter.findData(LOCAL))
    pick(page, None)
    page.ask_new_button.click()
    assert wait(lambda: len(fake.calls) == 2 and not page.bulk_busy)
    assert sorted(fake.calls) == [("block_new", "a-run", False, LOCAL), ("block_new", "b-run", False, LOCAL)]
    assert page.message.text().startswith("Asked again for every sandbox on this machine")
    assert widgets.SHOWN == [], "tightening needs no question first"


def test_block_everything_new_is_not_offered_for_a_sandbox_that_ended(env, qapp, page):
    ended_run(env, page, "old-session")
    page.poll()
    pick(page, (LOCAL, "old-session"))
    assert not page.block_new_button.isEnabled() and not page.ask_new_button.isEnabled()
    assert "ended" in page.block_new_button.toolTip()


def test_the_backend_commands_are_the_ones_a_person_could_type(env, qapp, page, monkeypatch):
    sai = page.sai
    called = []
    monkeypatch.setattr(sai, "call", lambda *a, **k: called.append(list(a)) or (0, "{}", ""))
    monkeypatch.setattr(sai, "host_run", lambda host, *a, **k: called.append([host, *a]) or (0, "{}", ""))
    sai.answer_all("allow", "run", run="a-run")
    sai.answer_all("deny", None)
    sai.answer_all("allow", "once", ids=["1763600000-1-1", "1763600000-1-2", "1763600000-1-1"])
    assert sai.answer_all("allow", "once", ids=[]) == (2, "", "invalid answer")
    assert sai.answer_all("allow", "once", ids=["x; id"]) == (2, "", "invalid answer")
    sai.block_new("a-run", True)
    sai.block_new("a-run", False, host="ct1")
    assert called == [["approvals", "allow", "--all", "--run", "a-run", "--scope", "run", "--json"],
                      ["approvals", "deny", "--all", "--json"],
                      ["approvals", "allow", "--all", "--scope", "once", "--only",
                       "1763600000-1-1,1763600000-1-2", "--json"],
                      ["approvals", "kinds", "a-run", "young-packages=deny", "new-packages=deny", "pushes=deny",
                       "--json"],
                      ["ct1", "approvals", "kinds", "a-run", "young-packages=ask", "new-packages=ask", "pushes=ask",
                       "--json"]]


def test_the_backend_refuses_what_it_would_not_send(env, qapp, page, monkeypatch):
    sai = page.sai
    monkeypatch.setattr(sai, "call", lambda *a, **k: pytest.fail("sent"))
    for run in ("--scope", "a b", "../x", ""):
        assert sai.answer_all("deny", None, run=run)[0] == 2, run
        assert sai.block_new(run)[0] == 2, run
    assert sai.answer_all("allow", "forever")[0] == 2 and sai.answer_all("maybe")[0] == 2
    monkeypatch.setattr(sai, "max_scope", lambda: "run")
    status, _, err = sai.answer_all("allow", "always")
    assert status == 2 and "administrator's policy" in err


def test_the_report_is_read_strictly(env):
    good = backend.answer_report((0, json.dumps({
        "decision": "allow", "scope": "run", "answered": 2, "questions": [{"id": "1-2-3", "sandbox": "a\x1b[31m",
                                                                         "kind": "connect", "scope": "run"}],
        "skipped": [{"id": "4", "sandbox": "a", "kind": "canary", "why": "left"}], "failed": []}), ""))
    assert good["answered"] == 2 and good["scope"] == "run" and good["skipped"][0]["why"] == "left"
    assert "\x1b" not in good["questions"][0]["sandbox"]
    for bad in ("", "[]", "{}", '{"answered": "2"}', '{"answered": true}', "not json"):
        assert backend.answer_report((0, bad, "")) is None, bad


# -- another host's sandboxes: the same commands there, over SSH --


@pytest.fixture
def sent(page, monkeypatch):
    calls = []
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: calls.append((host, list(argv))) or
                        (0, json.dumps({"decision": argv[1], "scope": argv[argv.index("--scope") + 1], "answered": 1,
                                        "questions": [{"id": "9-1-1", "sandbox": "claude-r", "kind": "dns",
                                                       "scope": "run"}], "skipped": [], "failed": []}), ""))
    monkeypatch.setattr(page.sai, "host_run", lambda host, *a, **k: calls.append((host, list(a))) or (0, "[]", ""))
    monkeypatch.setattr(page.sai, "host_questions", lambda *a, **k: [])
    return calls


LOOKUP = {"id": "9-1-1", "run": "claude-r", "sandbox": "claude-r", "kind": "dns", "question": "look up files.example.org",
          "max_scope": "always", "seconds_left": 40, "timeout": 60}


def test_another_hosts_sandbox_is_answered_there_with_its_run(env, qapp, page, wait, sent):
    listed_remote(page, "ct1", LOOKUP)
    page.fill_hosts(["ct1"])
    page.host_filter.setCurrentIndex(page.host_filter.findData("ct1"))
    page.show_all()
    pick(page, ("ct1", "claude-r"))
    page.bulk_actions[("allow", "run")].trigger()
    assert wait(lambda: sent and not page.bulk_busy)
    assert sent[0] == ("ct1", ["approvals", "allow", "--all", "--run", "claude-r", "--scope", "run", "--only", "9-1-1", "--json"])
    assert page.message.text().startswith("Open questions allowed for this run: 1, claude-r")
    pick(page, None)
    sent.clear()
    page.answered_there.clear()
    listed_remote(page, "ct1", LOOKUP)  # (this fake host did not apply the answer: it lists the question again)
    page.bulk_actions[("deny", "once")].trigger()
    assert wait(lambda: sent and not page.bulk_busy)
    assert sent[0] == ("ct1", ["approvals", "deny", "--all", "--scope", "once", "--json"]), "every sandbox of the host (a deny refuses whatever is open)"


def test_a_host_with_an_older_sandbox_ai_is_told_to_update(env, qapp, page, wait, monkeypatch):
    listed_remote(page, "ct1", LOOKUP)
    page.fill_hosts(["ct1"])
    page.host_filter.setCurrentIndex(page.host_filter.findData("ct1"))
    page.show_all()
    pick(page, ("ct1", "claude-r"))
    monkeypatch.setattr(page.sai, "host_command_options", lambda host, *command, fresh=False: {"--scope", "--no-open"})
    monkeypatch.setattr(page.sai, "host_run", lambda *a, **k: (0, "[]", ""))
    monkeypatch.setattr(page.sai, "host_questions", lambda *a, **k: [])
    page.bulk_actions[("deny", "run")].trigger()
    assert wait(lambda: not page.bulk_busy)
    assert "too old" in page.message.text() and backend.too_old_said(page.message.text()) is not None


# -- the right-click menu and the keys --


def test_every_button_is_in_the_right_click_menu_too(env, qapp, page):
    two_runs(env, page)
    pick(page, (LOCAL, "a-run"))
    menu = widgets.menu_of(page.open)
    entries = widgets.menu_entries(menu)
    texts = [text.strip() for text, _ in entries]
    for wanted in ("Allow all open questions…", "Allow all once…", "Allow all for this run…", "Allow all always…",
                   "Deny all open questions", "Deny all for this run", "Deny all once", "Block all always",
                   "Block everything new", "Ask again about everything new"):
        assert wanted in texts, (wanted, texts)
    assert all(enabled for text, enabled in entries if text.strip() in texts[-10:])
    by_text = {a.text(): a for a in menu.actions()}
    assert by_text["Block everything new"].isEnabled() and "approvals kinds" in by_text["Block everything new"].toolTip()


def test_the_tab_order_goes_through_both_choosers_and_the_new_buttons(env, qapp, page):
    two_runs(env, page)
    page.show()
    chain, widget = [], page.host_filter
    for _ in range(200):
        if widget.focusPolicy() != QtWidgets.QWidget().focusPolicy().NoFocus and widget.isVisibleTo(page):
            chain.append(widget)
        widget = widget.nextInFocusChain()
        if widget is page.host_filter:
            break
    assert chain.index(page.sandbox_filter) == chain.index(page.host_filter) + 1
    for button in page.bulk_buttons:
        assert button in chain
    assert chain.index(page.bulk_allow_button) > chain.index(page.kind_button)


# -- the real command line, through the page --


def test_deny_all_through_the_real_command_line(env, qapp, page, wait):
    """No fakes: the page's button runs `sandbox-ai approvals deny --all --run a-run --scope run --json`, which writes
    the answers of that sandbox only."""
    one, two = two_runs(env, page)
    pick(page, (LOCAL, "a-run"))
    page.bulk_actions[("deny", "run")].trigger()
    assert wait(lambda: not page.bulk_busy, 60)
    assert sorted(p.stem for p in one.glob("*.answer")) == [ident(1, 1), ident(1, 2)]
    assert not list(two.glob("*.answer")), "the other sandbox keeps its questions"
    assert json.loads((one / f"{ident(1, 1)}.answer").read_text())["decision"] == "deny"
    assert page.message.text().startswith("Open questions refused for this run: 2, a-run")
