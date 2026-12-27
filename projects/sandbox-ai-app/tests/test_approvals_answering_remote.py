"""Network review 2 (user 2026-12-10: in a remote sandbox "Auflösen freigeben" was set, yet the agent said it did not work):
the ANSWERING side in the app. Every button of a question of ANOTHER host runs `sandbox-ai approvals ...` on THAT host
(`hosts run HOST --`), with that host's question id - never this machine's sandbox-ai, never another host's same
numbered question - and says "allowed" only after that host's command succeeded (the command succeeds only when the
host's sandbox applied the answer: tests/test_network_answering_side.py). Fakes: the host's sandbox-ai (host_answer,
host_run), nothing else."""
import json
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import approvals_sections, backend, pages, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)

BASE = int(time.time())
LOOKUP = {"id": f"{BASE}-4711-1", "run": "claude-r", "sandbox": "claude-r", "kind": "dns",
          "question": "look up the name files.example.org", "max_scope": "always", "seconds_left": 40, "timeout": 60}
CONNECTION = {"id": f"{BASE}-4711-2", "run": "claude-r", "sandbox": "claude-r", "kind": "connect",
              "question": "connect to 192.0.2.7:8443", "max_scope": "always", "seconds_left": 40, "timeout": 60,
              "destination": "192.0.2.7:8443", "port": 8443}


def listed(page, host, *items):
    page.remote[host] = backend.remote_questions(host, list(items), page.sai.question_id)
    page.remote_seen[host] = time.monotonic()
    page.show_all()


def entry_of(page, host, ident):
    return next(e for k, e in page.questions.items() if k[0] == host and k[2] == ident)


def select_of(page, host, ident):
    row = next(r for r in range(page.open.rowCount()) if pages.row_key(page.open, r)[0] == host
               and pages.row_key(page.open, r)[2] == ident)
    page.open.clearSelection()
    page.open.selectRow(row)


@pytest.fixture
def sent(page, monkeypatch):
    """Everything that would run sandbox-ai: [(where, argv)] - "local" for this machine's, else the host's name."""
    calls = []
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: calls.append((host, list(argv))) or
                        (0, "claude-r: allow (run): look up\n  files.example.org -> 93.184.216.34", ""))
    monkeypatch.setattr(page.sai, "answer", lambda *a, **k: calls.append(("local", list(a))) or (0, "", ""))
    monkeypatch.setattr(page.sai, "call", lambda *a, **k: calls.append(("local", list(a))) or (0, "", ""))
    reads = (["approvals", "watch"], ["approvals", "list"], ["list", "--json"])

    def host_run(host, *a, **k):
        if list(a[:2]) in reads or list(a[:1]) in (["list"], ["activity"]):
            # (the page's own reads of the host's questions, and of what the asking run did with the address before -
            # a connection question's Details, r3 A14: nothing changes)
            return 0, "[]", ""
        calls.append((host, list(a)))
        return 0, "", ""
    monkeypatch.setattr(page.sai, "host_run", host_run)
    monkeypatch.setattr(page.sai, "host_questions", lambda *a, **k: [])
    return calls


def test_a_lookup_of_another_host_is_answered_there_with_its_id_scope_and_host(env, qapp, page, wait, sent):
    listed(page, "ct1", LOOKUP)
    select_of(page, "ct1", LOOKUP["id"])
    assert page.allow_run_button.isEnabled()
    page.allow_run_button.click()
    assert wait(lambda: sent and not page.answers)
    assert sent == [("ct1", ["approvals", "allow", LOOKUP["id"], "--scope", "run"])], \
        "on ct1, its id, the button's scope; this machine's sandbox-ai is never run"
    assert page.message.text().startswith("Allowed for this run") and "HTTPS (port 443)" in page.message.text()


@pytest.mark.parametrize("scope", ["once", "run", "always"])
def test_the_buttons_of_a_lookup_are_once_run_always_and_nothing_else(env, qapp, page, wait, sent, scope):
    """What "Auflösen freigeben" is in the app: a lookup question's Allow buttons (a name opens HTTPS, port 443, of its
    addresses). Each runs `approvals allow ID --scope S`; the note after says what it opened."""
    listed(page, "ct1", LOOKUP)
    select_of(page, "ct1", LOOKUP["id"])
    button = {"once": page.allow_button, "run": page.allow_run_button, "always": page.allow_always_button}[scope]
    assert button.isEnabled(), button.toolTip()
    assert "HTTPS (port 443)" in button.toolTip(), "a lookup's button says what the name opens"
    button.click()
    assert wait(lambda: sent and not page.answers)
    assert sent == [("ct1", ["approvals", "allow", LOOKUP["id"], "--scope", scope])]
    assert "A name opens HTTPS (port 443) of its addresses" in page.message.text()


def test_allowed_is_said_only_after_the_host_answered(env, qapp, page, wait, monkeypatch):
    listed(page, "ct1", LOOKUP)
    select_of(page, "ct1", LOOKUP["id"])
    release = []

    def slow(host, argv, timeout=None):
        while not release:
            time.sleep(0.02)
        return 0, "claude-r: allow (run): look up files.example.org", ""
    monkeypatch.setattr(page.sai, "host_answer", slow)
    page.allow_run_button.click()
    assert page.message.text() == "Sending the answer…"
    assert not page.allow_run_button.isEnabled(), "the answer is on its way: not sent twice"
    release.append(1)
    assert wait(lambda: not page.answers)
    assert page.message.text().startswith("Allowed for this run")


def test_an_allow_the_hosts_sandbox_refused_is_an_error_not_allowed(env, qapp, page, wait, monkeypatch):
    """The host's `approvals allow` failed: the sandbox could not apply it (the kill switch, nft), ssh failed, an older
    sandbox-ai there: said as not answered with the host's own words - never "Allowed", no Undo, answerable again."""
    listed(page, "ct1", LOOKUP)
    select_of(page, "ct1", LOOKUP["id"])
    why = "sandbox-ai approvals: 4711: not allowed - the sandbox did not apply it (could not be applied: nft)"
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: (1, "", why))
    page.allow_run_button.click()
    assert wait(lambda: not page.answers)
    text = page.message.text()
    assert text.startswith("Not answered: ") and "the sandbox did not apply it" in text and "Allowed" not in text, text
    assert not page.undo_button.isVisible()
    assert entry_of(page, "ct1", LOOKUP["id"]) and ("ct1", "claude-r", LOOKUP["id"]) not in page.answered_there
    assert page.allow_run_button.isEnabled(), "still open: the human may answer again"
    assert any(shown[0] == "Not answered" for shown in __import__("sandbox_ai_app.short_notices",
                                                                  fromlist=["SHOWN"]).SHOWN)


def test_two_hosts_with_the_same_question_id_are_answered_each_on_its_own(env, qapp, page, wait, sent):
    other = {**LOOKUP, "run": "claude-s", "sandbox": "claude-s"}
    listed(page, "ct1", LOOKUP)
    listed(page, "ct2", other)
    assert {k[0] for k in page.questions} == {"ct1", "ct2"}, "keys include the host"
    select_of(page, "ct2", LOOKUP["id"])
    page.allow_button.click()
    assert wait(lambda: sent and not page.answers)
    assert sent == [("ct2", ["approvals", "allow", LOOKUP["id"], "--scope", "once"])]
    assert ("ct1", "claude-r", LOOKUP["id"]) not in page.answered_there
    assert ("ct2", "claude-s", LOOKUP["id"]) in page.answered_there
    select_of(page, "ct1", LOOKUP["id"])
    assert page.allow_button.isEnabled(), "ct1's one is still waiting for its own answer"


def test_a_question_of_a_restarted_run_is_gone_not_an_error(env, qapp, page, wait, monkeypatch):
    """The list was read before the run restarted: its old id is no open question there. Said quietly, never sent
    again, never in the error colour."""
    listed(page, "ct1", LOOKUP)
    select_of(page, "ct1", LOOKUP["id"])
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: (
        1, "", f"sandbox-ai approvals: no open question {LOOKUP['id']}; see sandbox-ai approvals list"))
    page.allow_run_button.click()
    assert wait(lambda: not page.answers)
    assert page.message.text().startswith("No longer open"), page.message.text()
    assert ("ct1", "claude-r", LOOKUP["id"]) in page.gone


def test_a_timed_out_question_of_another_host_is_still_answered_there(env, qapp, page, wait, sent):
    late = {**LOOKUP, "state": "timeout", "seconds_left": 0, "answerable": True}
    listed(page, "ct1", late)
    page.state_tabs.setCurrentIndex([page.state_tabs.tabData(i) for i in range(page.state_tabs.count())].index("timeout"))
    select_of(page, "ct1", LOOKUP["id"])
    assert "timed out" in pages.state_text(entry_of(page, "ct1", LOOKUP["id"])[1])
    assert page.allow_run_button.isEnabled(), page.allow_run_button.toolTip()
    page.allow_run_button.click()
    assert wait(lambda: sent and not page.answers)
    assert sent == [("ct1", ["approvals", "allow", LOOKUP["id"], "--scope", "run"])]


def test_the_notification_of_a_remote_question_answers_on_its_host(env, qapp, page, wait, sent):
    from sandbox_ai_app import ui
    listed(page, "ct1", LOOKUP)
    listed(page, "ct2", {**LOOKUP, "run": "claude-s", "sandbox": "claude-s"})

    class Window:
        approvals = page
        question_actions = ui.MainWindow.question_actions
        answer_question = ui.MainWindow.answer_question

        def open_question(self, key):
            pass

        def notify(self, *args, **kwargs):
            raise AssertionError(f"not answered: {args}")

        def close_settled_toasts(self):
            pass

    window = Window()
    key = ("ct1", "claude-r", LOOKUP["id"])
    labels = {label: action for label, action in [(a[0], a[1]) for a in window.question_actions(key)]}
    assert "Allow for this run" in labels and "Deny for this run" in labels
    labels["Allow for this run"]()
    assert wait(lambda: sent and not page.answers)
    assert sent == [("ct1", ["approvals", "allow", LOOKUP["id"], "--scope", "run"])]
    labels["Deny for this run"] and None
    sent.clear()
    other = ("ct2", "claude-s", LOOKUP["id"])
    dict((a[0], a[1]) for a in window.question_actions(other))["Deny for this run"]()
    assert wait(lambda: sent and not page.answers)
    assert sent == [("ct2", ["approvals", "deny", LOOKUP["id"], "--scope", "run"])]


def test_a_connection_of_another_host_allowed_as_a_name_keeps_the_flag_on_that_host(env, qapp, page, wait, sent):
    named = {**CONNECTION, "claimed": "files.example.org",
             "name_offer": {"name": "files.example.org", "proof": "resolver"}}
    listed(page, "ct1", named)
    select_of(page, "ct1", CONNECTION["id"])
    page.name_actions["run"].trigger()
    assert wait(lambda: sent and not page.answers)
    assert sent == [("ct1", ["approvals", "allow", CONNECTION["id"], "--scope", "run", "--name"])]


@pytest.mark.parametrize("options", [["--name"], ["--domain", "example.org"], ["--all-of-kind"],
                                     ["--all-of-kind", "--host", "--keep"], ["--address"]])
def test_an_older_host_is_told_to_update_not_sent_an_option_it_does_not_know(env, qapp, monkeypatch, options):
    """Every option an answer sends is one newer sandbox-ai versions brought (--no-open 0.1.78, --name, --domain,
    --all-of-kind, --host/--keep): an older host said "unrecognized arguments" and the human read that the answer was
    wrong. Said as an update to do, and nothing is sent."""
    sai = backend.SandboxAI()
    asked = []

    def host_run(name, *args, timeout=120, input=None):
        if args and args[-1] == "--help":
            return 0, "  --scope S\n  --no-open\n", ""
        asked.append((name, *args))
        return 0, "", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {"ct1": {"version": "0.1.77"}})
    status, _, err = sai.host_answer("ct1", ["approvals", "allow", "1-2-3", "--scope", "run", *options])
    assert status == 2 and "too old" in err and options[0] in err and backend.too_old_said(err) == ("ct1", False), \
        (status, err)  # (its box: Update sandbox-ai on ct1)
    assert not asked, "nothing sent"
    assert sai.host_answer("ct1", ["approvals", "allow", "1-2-3", "--scope", "run"])[0] == 0


# --- Allowed now of a start on another host: Revoke, Keep for later starts, Allow everything -----------------------

SHOWN = {"run": "api", "https": [{"address": "93.184.216.34", "names": ["files.example.org"]}], "tcp": [],
         "from_questions": {}}


@pytest.fixture
def allowed(qapp, env, page, monkeypatch):
    """The Allowed now section looking at the start `api` of host ct1 (its `net show` read there, as an SSH command)."""
    ran = []

    def host_run(host, *argv, timeout=120, input=None, limit=None):
        ran.append((host, *argv))
        return (0, json.dumps(SHOWN), "") if argv[:2] == ("net", "show") and "--json" in argv else (0, "done", "")

    def at_once(function, *args, done=None, **kwargs):
        try:
            result, error = function(*args), None
        except Exception as exc:  # noqa: BLE001 - as background gives it
            result, error = None, exc
        if done:
            done(result, error)
    monkeypatch.setattr(page.sai, "host_run", host_run)
    monkeypatch.setattr(page.sai, "call", lambda *a, **k: ran.append(("local", *a)) or (0, "", ""))
    monkeypatch.setattr(page.sai, "require_options", lambda *a, **k: None)
    monkeypatch.setattr(approvals_sections, "background", at_once)
    monkeypatch.setattr(approvals_sections, "ask_first", lambda *a, **k: True)
    page.header.choose("ct1", "api")
    section = page.allowed
    section.refresh()
    assert section.rows_run == "ct1:api"
    ran.clear()
    return section, ran


def test_revoke_and_keep_of_a_start_on_another_host_run_there(allowed):
    section, ran = allowed
    section.tree.selectAll()
    section.revoke_selected()
    assert ran[0][:4] == ("ct1", "net", "revoke", "api") and "--allow-host" in ran[0] and ran[0][-1] != "local"
    assert not [call for call in ran if call[0] == "local"], "this machine's sandbox-ai is never asked"
    ran.clear()
    section.keep_run(False)
    assert ran[0] == ("ct1", "net", "show", "api", "--keep"), "the REMOTE project's file is written, on that host"


def test_a_start_that_left_the_list_meanwhile_is_not_revoked_on_this_machine(allowed):
    """The page read the rows of `api` on ct1; the list of other hosts' starts no longer has it: Revoke, Keep, Untaint
    still go to ct1 (where the rows are from), never to this machine's sandbox-ai with the page's key ("ct1:api") as
    a run name."""
    section, ran = allowed
    page_header = section.header
    page_header.set_remote({})  # the start is gone from the list of starts
    section.tree.selectAll()
    section.revoke_selected()
    section.keep_run(True)
    section.untaint_run()
    assert ran and all(call[0] == "ct1" and call[1:4] in (("net", "revoke", "api"), ("net", "show", "api"),
                                                         ("net", "untaint", "api")) for call in ran), ran


# --- the Blocked list of a start on another host --------------------------------------------------------------------

def test_the_blocked_lookup_of_another_host_is_answered_as_a_question_there_never_as_net_allow(env, qapp, page, wait,
                                                                                                monkeypatch):
    """A lookup row with a question (the sandbox asked, nobody answered in time): Allow for this run is the answer to
    that question on ITS host - only the name's public addresses; Allow always keeps it as such an answer there."""
    entry = {"time": "2026-12-10T10:00:00Z", "kind": "unanswered", "what": "lookup of files.example.org", "run": "claude-r",
             "question": LOOKUP["id"], "question_kind": "dns", "count": 1, "process": "curl",
             "actions": ["allow-run", "allow-always", "deny-run", "ask-again"], "reason": "not answered"}
    ran = []

    def host_run(host, *argv, timeout=120, **kwargs):
        if argv[:2] == ("approvals", "blocked"):
            return 0, json.dumps([entry]), ""
        ran.append((host, *argv))
        return 0, "", ""
    monkeypatch.setattr(page.sai, "host_run", host_run)
    monkeypatch.setattr(page.sai, "call", lambda *a, **k: ran.append(("local", *a)) or (0, "", ""))
    page.header.set_remote({"ct1": [("api", {"agent": "claude", "workspace": "/srv/p"})]})
    assert page.header.choose("ct1", "api")
    blocked = page.blocked
    monkeypatch.setattr(approvals_sections, "ask_first", lambda *a, **k: True)
    blocked.refresh(force=True)
    assert wait(lambda: blocked.reading is None and blocked.entries)
    blocked.table.selectRow(0)
    for action, scope in (("allow-run", "run"), ("allow-always", "always")):
        ran.clear()
        blocked.act(action)
        assert wait(lambda: blocked.acting is None and ran)
        assert ran == [("ct1", "approvals", "allow", LOOKUP["id"], "--scope", scope)], ran
        blocked.table.selectRow(0)


# --- Allow… with DNS: what it does and does not open ----------------------------------------------------------------

def test_allowing_dns_says_the_addresses_stay_closed_and_what_follows(env, qapp, monkeypatch):
    """"Auflösen freigeben" through Allow… › DNS opens real lookups only: before it is sent the question says that the
    connection to an address they give is the next question (or the name itself is allowed), not that all is open."""
    from sandbox_ai_app import ui
    asked = []
    monkeypatch.setattr(ui, "ask_first", lambda parent, action, title, text, accept, **k: asked.append(text) or False)
    dialog = ui.NetworkDialog(None, {}, "Allow", {"--dns", "--allow-host"})
    assert "addresses they give stay closed" in dialog.dns.toolTip()
    ui.SandboxesPage.network_send(object(), "ct1", "api", "allow", "Allow for api on ct1", ["--dns"], False, set(), None)
    assert asked and "--dns" in asked[0] and "Real DNS lookups only" in asked[0]
    assert "asked about on the Approvals page" in asked[0] and "(on ct1)" in asked[0]
    asked.clear()
    ui.SandboxesPage.network_send(object(), "ct1", "api", "allow", "Allow", ["--allow-host", "pypi.org"], False, set(),
                                  None)
    assert asked and "Real DNS" not in asked[0], "said where it applies only"


# --- Undo and Ask again of a question of another host ---------------------------------------------------------------

def test_undo_of_an_answer_to_another_hosts_question_asks_it_again_there(env, qapp, page, wait, monkeypatch):
    """Undo takes an answer back with `approvals ask-again ID` (the run forgets it); for a question of another host that
    is that host's command - it was refused here as "not an answer" (host_answer takes allow and deny only)."""
    listed(page, "ct1", LOOKUP)
    select_of(page, "ct1", LOOKUP["id"])
    ran = []

    def host_run(host, *argv, timeout=120, **kwargs):
        if argv[:2] in (("approvals", "watch"), ("approvals", "list")):
            return 0, "[]", ""
        ran.append((host, *argv))
        return 0, "", ""
    monkeypatch.setattr(page.sai, "host_run", host_run)
    monkeypatch.setattr(page.sai, "host_questions", lambda *a, **k: [])
    monkeypatch.setattr(page.sai, "require_options", lambda *a, **k: None)
    page.allow_run_button.click()
    assert wait(lambda: ran and not page.answers)
    assert ran == [("ct1", "approvals", "allow", LOOKUP["id"], "--scope", "run")]
    assert page.undo_button.isVisibleTo(page), "an answer can be taken back for a few seconds"
    ran.clear()
    page.undo()
    assert wait(lambda: ran and not page.answers)
    assert ran == [("ct1", "approvals", "ask-again", LOOKUP["id"])], ran
    assert "Not answered" not in page.message.text() and "not an answer" not in page.message.text()
