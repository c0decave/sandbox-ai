"""The CLI's rule of a start a canary paused, in the app (0.2.87): whatever resumes or restarts it is refused by
sandbox-ai with the code `canary-paused` (its words: "NAME is paused by a canary (a planted credential was read or
sent: WHAT): ...") unless the human answers. Forcing test: every way the app shows such a refusal - a warning box of
any page (widgets.inform: the one funnel of every failed command), a live action's structured refusal
(live_fixes.handled), the restart question, the Sessions page's buttons with a faked refusal - ends in the
canary's own dialog (canary-resume: it names the canary and what it met, No first); a No leaves the start paused
(nothing is sent), a Yes sends `sandbox-ai canaries resume NAME` to the start's host and repeats what was asked.
Never the plain resume, never the usual restart confirmation. Offscreen, the launcher's real words."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QAbstractButton, QDialog, QFileDialog, QInputDialog, QMenu  # noqa: E402

from sandbox_ai_app import (  # noqa: E402
    backend, canary_pause, live_fixes, ran, restart_question, widgets,
)
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests

WHAT = "credentials/aws opened by cat (pid 4711)"
WORDS = (f"sandbox-ai: one is paused by a canary (a planted credential was read or sent: {WHAT}): to resume it is "
         "your answer alone, never a flag's or a script's - asked on a terminal; or continue it first with: "
         "sandbox-ai canaries resume one (end it instead: sandbox-ai stop one)")
REFUSED = (1, "", WORDS)  # exit status 1, the words on standard error
# (0.2.87, live audit r6 G2) the same refusal of a start that was stopped with the canary unanswered - only its mark
# is left (fixes.canary_refusal with canary_state "was paused"): its resume, restart, copy, move, duplicate, export
WAS = (f"sandbox-ai: one was paused by a canary (a planted credential was read or sent: {WHAT}): to start it again is "
       "your answer alone, never a flag's or a script's - asked on a terminal; or answer the canary first with: "
       "sandbox-ai canaries resume one (remove it instead: sandbox-ai delete one)")
# what thaws, resumes or restarts a start, or changes it while it runs (sandbox-ai refuses each for a canary's pause)
ACTS = {"resume", "attach", "shell", "mode", "mcp", "kits", "plugins", "toolchain", "workspace", "devices", "agents",
        "browser", "net", "limits", "rules", "restart-agent"}
READS = {"--help", "list", "show", "status", "plan", "catalog", "--check", "--dry-run", "blocked", "history", "scan",
         "available", "elsewhere", "export", "--show", "--list", "log", "top"}
LIVE = (1, json.dumps({"ok": False, "refused": WORDS[12:], "code": "canary-paused", "resume": "one",
                       "canary": WHAT}), "")


def session(name, state, host="local", **record):
    return backend.Instance("session", f"session:{name}", name, run=f"codex-{name}" if state != "stopped" else None,
                            session=name, agent="codex", state=state, host=host,
                            record={"kind": "session", "state": state, "attachable": True, **record})


def test_the_refusals_words_and_its_json_are_read():
    assert canary_pause.said(WORDS) == ("one", WHAT)
    assert canary_pause.said(LIVE[1]) == ("one", WHAT)
    assert canary_pause.said("sandbox-ai: one is paused: resume it first (sandbox-ai resume one)") is None
    assert canary_pause.said(WORDS[-200:]) == ("one", ""), "a caller kept only the end of it"
    assert canary_pause.refused(REFUSED) and canary_pause.refused(LIVE)
    refused = backend.live_refused(*LIVE)
    assert refused.code == "canary-paused" and refused.canary == WHAT and refused.resume == "one"
    assert "canary-paused" in backend.LIVE_CODES
    with pytest.raises(backend.AgentsRefused) as mode:  # (sandbox-ai mode ... --json: the mode change's refusal)
        backend.mode_answer((1, json.dumps({"error": WORDS[12:], "code": "canary-paused", "resume": "one",
                                            "canary": WHAT}), ""))
    assert mode.value.code == "canary-paused" and mode.value.canary == WHAT and mode.value.resume == "one"


def test_this_machines_list_says_whose_pause_it_is(tmp_path):
    (tmp_path / "paused").write_text(f"canary\n{WHAT}\n")
    assert backend.paused_by(str(tmp_path)) == {"paused_by": "canary", "canary": WHAT}
    (tmp_path / "paused").write_text("")
    assert backend.paused_by(str(tmp_path)) == {} and backend.paused_by(None) == {}
    assert backend.paused_by(str(tmp_path / "none")) == {}
    assert canary_pause.by_canary(session("one", "paused", paused_by="canary", canary=WHAT))
    assert canary_pause.by_canary(session("one", "paused", paused_by="canary", canary=""))  # (it said nothing)
    assert canary_pause.what(session("one", "paused", paused_by="canary", canary=WHAT)) == WHAT


@pytest.fixture
def page(window, monkeypatch):  # noqa: F811
    one = window.sandboxes
    window.show_page("sandboxes", raise_window=False)
    monkeypatch.setattr(one, "several", lambda: False)
    monkeypatch.setattr(one, "stale", lambda instance: None, raising=False)
    one.ran, one.asked, one.yes, one.refuses, one.refused = [], [], True, True, []
    one.words = REFUSED  # (what a refused command says: REFUSED, or (1, "", WAS) for a stopped marked start)
    monkeypatch.setattr(widgets, "AUTO_FIX", True, raising=False)  # (a warning goes on to its fix, as with a human)

    def host_run(host, *args, **kw):
        acts = args[:1] and args[0] in ACTS and not READS & set(args) or args[:2] in (
            ("session", "resume"), ("session", "attach"), ("canaries", "resume"))
        if not acts:  # (a look - the window's own reads too - refuses nothing and is not counted)
            return ran.note(host, (0, "{}", ""))
        one.ran.append((host, *args))
        if args[:2] == ("canaries", "resume"):
            one.refuses = False  # (resumed: what is asked again goes through)
            return ran.note(host, (0, "", ""))
        if one.refuses:
            one.refused.append((host, *args))
        return ran.note(host, one.words if one.refuses else (0, "", ""))

    def call(*args, **kw):
        if args[:2] == ("hosts", "run"):
            return host_run(args[2], *args[4:])
        return host_run("local", *args)
    monkeypatch.setattr(one.sai, "host_run", host_run)
    monkeypatch.setattr(one.sai, "call", call)
    monkeypatch.setattr(type(one.sai), "canary_resume", lambda self, host, run: host_run(
        host, "canaries", "resume", "--", run))

    def ask_first(parent, action, title, text, accept, *more, **named):
        one.asked.append((action, text, named.get("reject")))
        return one.yes if action == "canary-resume" else True
    monkeypatch.setattr(widgets, "ask_first", ask_first)
    monkeypatch.setattr(restart_question, "ask_first", ask_first)
    def now(function, *args, done=None, **kw):  # (widgets.background without its thread: the answer, or the error)
        try:
            result, error = function(*args), None
        except Exception as exc:  # noqa: BLE001 - delivered, as the thread's is
            result, error = None, exc
        if done is not None:
            done(result, error)
    from sandbox_ai_app import ui_sessions_actions, ui_sessions_live
    for module in (live_fixes, canary_pause, ui_sessions_live, ui_sessions_actions):
        monkeypatch.setattr(module, "background", now)
    one.tabs = []
    monkeypatch.setattr(restart_question, "restart_in_tab", lambda page_, sai, host, name, words:
                        one.tabs.append((host, name, list(words))))
    canary_pause.ANSWERED.clear()
    canary_pause.SEEN.clear()
    canary_pause.STOPPED.clear()
    yield one
    canary_pause.ANSWERED.clear()
    canary_pause.SEEN.clear()
    canary_pause.STOPPED.clear()


def settle(qapp):
    for _ in range(8):
        qapp.processEvents()


def canary_asks(page):
    return [asked for asked in page.asked if asked[0] == "canary-resume"]


def sent(page, word):
    return [ran_ for ran_ in page.ran if word in ran_[1:3]]


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("yes", [True, False])
def test_any_warning_with_the_refusal_is_the_canarys_dialog(page, qapp, host, yes):
    """The one funnel: a failed command of any page, dialog or window is shown through widgets.warn."""
    page.yes = yes
    again = []
    ran.note(host, REFUSED)
    widgets.inform(page, "Add MCP server", WORDS, warning=True, unlock=lambda: again.append(1),
                   unlock_host=None if host == "local" else host)
    settle(qapp)
    asks = canary_asks(page)
    assert len(asks) == 1 and "canary" in asks[0][1] and "one" in asks[0][1] and WHAT in asks[0][1]
    assert asks[0][2] == "No", "No is the dialog's other button (the default)"
    if yes:
        assert page.ran == [(host, "canaries", "resume", "--", "one")] and again == [1], "then what was asked again"
    else:
        assert page.ran == [] and again == [], "a No leaves it paused"


def test_a_refusal_right_after_a_yes_is_shown_not_asked_again(page, qapp):
    widgets.inform(page, "Resume", WORDS, warning=True)
    settle(qapp)
    widgets.inform(page, "Resume", WORDS, warning=True)
    settle(qapp)
    assert len(canary_asks(page)) == 1


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("yes", [True, False])
def test_a_live_actions_structured_refusal_is_the_canarys_dialog(page, qapp, host, yes):
    """MCP attach, kits, plugins, toolchain, workspace add, devices add, the mode change: live_fixes.handled."""
    page.yes = yes
    again = []
    refused = backend.live_refused(*LIVE)
    assert live_fixes.handled(page, page.sai, host, refused, lambda: again.append(1), "Add MCP server")
    asks = canary_asks(page)
    assert len(asks) == 1 and WHAT in asks[0][1]
    assert page.ran == ([(host, "canaries", "resume", "--", "one")] if yes else []) and again == ([1] if yes else [])
    assert not sent(page, "resume") or sent(page, "resume") == [(host, "canaries", "resume", "--", "one")]


RESTARTS = {
    "restart": lambda page, host: restart_question.restart_now(page, page.sai, host, "one"),
    "restart with": lambda page, host: restart_question.restart_option(page, page.sai, host, "one", "--gui"),
    "restart words": lambda page, host: restart_question.offer_restart(
        page, page.sai, host, "one", ["resume", "one", "--restart", "--mcp", "web"]),
}


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize("way", sorted(RESTARTS))
def test_a_restart_of_it_asks_the_canarys_question_never_the_usual_one(page, qapp, host, yes, way):
    """Restart, Restart with…, a live change's restart, MCP attach with a restart, the browser's Restart with it:
    all through restart_question."""
    page.yes = yes
    session("one", "paused", host, paused_by="canary", canary=WHAT)  # (listed so)
    RESTARTS[way](page, host)
    assert [action for action, *_ in page.asked] == ["canary-resume"], "not the restart confirmation"
    assert WHAT in page.asked[0][1]
    if yes:
        assert page.ran == [(host, "canaries", "resume", "--", "codex-one")]
        assert len(page.tabs) == 1 and page.tabs[0][:2] == (host, "one") and "--restart" in page.tabs[0][2]
    else:
        assert page.ran == [] and page.tabs == []


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize("state", ["paused", "stopped"])
def test_every_button_of_the_sessions_page_meets_the_dialog_and_a_no_leaves_it_paused(page, qapp, monkeypatch,
                                                                                       host, yes, state):
    """The drive: the selected start is paused by a canary but its entry does not say so (an older list, a pause
    since the last read) - every button that sends a command gets the faked refusal. Whatever was refused ends in
    the canary's dialog; with No nothing but the refused commands themselves was sent. STATE "stopped": it was
    stopped with the canary unanswered (0.2.87: the mark stays) - the refusal says "was paused by a canary", the
    answer takes the mark off on its host and the button's own action follows; the transfer dialogs (copy, move,
    duplicate, export) are forced in tests/test_r7_canary_marked.py."""
    page.yes = yes
    if state == "stopped":
        from sandbox_ai_app import stop_keep
        page.words = (1, "", WAS)
        monkeypatch.setattr(page, "resume_checked", lambda instance, go, words=None: go())
        monkeypatch.setattr(stop_keep, "again_before", lambda page_, sai, at, name, go, **kw: go(()))
        monkeypatch.setattr(page, "secrets_first", lambda *a, **k: False, raising=False)
    instance = session("one", state, host)
    monkeypatch.setattr(page, "current", lambda: instance)
    monkeypatch.setattr(page, "terminal", lambda *a, **k: None, raising=False)
    # (a dialog or menu a button opens is not waited for: the drive is about what the buttons send)
    monkeypatch.setattr(widgets, "exec_nonblocking", lambda *a, **k: 0, raising=False)
    monkeypatch.setattr(QDialog, "exec", lambda dialog, *a: 0)
    monkeypatch.setattr(QMenu, "exec", lambda menu, *a, **k: None)
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))
    for name in ("getOpenFileName", "getSaveFileName", "getOpenFileNames"):
        monkeypatch.setattr(QFileDialog, name, staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    page.update_buttons()
    pressed = []
    for name, button in [*page.session_buttons.items(), *page.run_named.items()]:
        if not isinstance(button, QAbstractButton) or not button.isEnabled() or name in ("delete", "stop"):
            continue
        before, page.refuses = len(page.ran), True
        del page.refused[:]
        canary_pause.ANSWERED.clear()
        page.asked.clear()
        try:
            fix = widgets.fix_of(button)
            (fix or button.click)()
        except Exception as exc:  # noqa: BLE001 - a button that needs more than this drive gives
            pressed.append((name, f"raised {type(exc).__name__}"))
            continue
        settle(qapp)
        new = page.ran[before:]
        if not page.refused:
            continue
        pressed.append((name, "refused"))
        assert canary_asks(page), f"{name}: refused for the canary, and no dialog of its own ({new})"
        resumed = [ran_ for ran_ in new if ran_[1:3] == ("canaries", "resume")]
        if yes:
            assert resumed and resumed[0][0] == host, (name, new)
        else:
            assert not resumed, f"{name}: a No, and still resumed ({new})"
    assert [name for name, how in pressed if how == "refused"], pressed
    assert "resume" in dict(pressed), pressed


# -- audit r6: the other windows, and who may send a resume or a restart at all ---------------------------------------
# The windows beside the Sessions page - the Checkpoints dialog's restore, the browser window's "Start it again" and
# display size, the restart after an update, the file manager's "Open in the browser" - are forced the same way in
# tests/test_r6_canary_windows.py and tests/test_r6_files_fixes.py. The scan below keeps the list of senders closed.

import ast  # noqa: E402
import pathlib  # noqa: E402

SENT_WORDS = {"resume", "--restart", "restart-agent"}
# Every module that puts one of SENT_WORDS into a command (a list or tuple of words, or an argument of a call), with
# how often, and how a start a canary paused is met there. A new sender changes a count: it goes through one of these
# (canary_pause.instead / first / resume before it is sent, widgets.warn or live_fixes.handled for its refusal) and
# is added here with its forcing test.
REVIEWED = {
    "backend_01_core.py": 5,  # builders of --restart commands the pages send after restart_question; a bridge's resume;
    #                           pentest_set's --restart (security_mode.pentest_change: canary_pause.instead first, a
    #                           canary's refusal its question - tests/test_pentest_mode_ui.py forces both);
    #                           outdated_update's --restart (moved from backend_03, R23: asked as before)
    "backend_02_projects_hosts.py": 3,  # resume --review-home / --restore-home; the fix plan's own words
    "backend_03_features.py": 10,  # builders for restart_question's terminal; canary_resume itself; update_all_restart
    #                                (sent only by update_restart.restart: canary_pause.first before and after)
    "backend_05_arguments.py": 7,  # the argument builders (restart_agent_args: also its --accepted-changes form, security r3)
    "browser_start.py": 2,  # restart with --browser: restart_question (instead)
    "canaries_view.py": 1,  # Start it again of a start that ended under a canary's pause: the Sessions page's
    #                         session("resume") (canary_pause.resume), the canary answered - test_review_092_app2_r2
    "checkpoints_dialog.py": 1,  # the resume after a restore of a start it paused itself: its refusal is the
    #                              canary's question (after_resume)
    "credentials_page.py": 1,  # secrets give --restart: restart_question
    "live_fixes.py": 1,  # "Resume and go on": canary_pause.resume first for a canary's pause (handled)
    "live_parts.py": 2,  # the restart's words for restart_question
    "operator_agents.py": 3,  # words for restart_question
    "operator_window.py": 2,  # act("session", "resume"): the Sessions page's session() - canary_pause.resume
    "project_editor.py": 1,  # the Sessions page's session("resume")
    "restart_question.py": 4,  # the one restart question: canary_pause.instead
    "safeguards_view.py": 2,  # restart_question.offer_restart
    "schedules_view.py": 1,  # a schedule's resume (sandbox-ai schedule resume): no start is resumed
    "session_login_switch.py": 4,  # Login…: an orphaned start's resume through the Sessions page's session(); the
    #                                give's --restart (canary_pause.instead first, its refusal the canary's question,
    #                                then the give again); the restart question's words (offer_restart) -
    #                                tests/test_session_login_switch_app.py forces both
    "ui_sessions_actions.py": 1,  # session(): canary_pause.resume for a start a canary paused
    "ui_sessions_live.py": 3,  # remote_action: canary_pause.resume; its refusal: the dialog. And session("resume")
    #                            again after the canary's yes for a stopped marked start (canary_marked, twice: the
    #                            row said it / the refusal said it) - tests/test_r7_canary_marked.py forces both
}
CALLS = {"host_run", "call", "host_terminal", "command", "checked", "act", "session", "remote_action", "host_json",
         "agents_json", "host_run_unlocking", "run_unlocking", "in_terminal"}  # what sends or starts a command


def senders(tree):
    """How often TREE puts one of SENT_WORDS into a command: an element of a list of words, or an argument of a
    call that sends one (CALLS)."""
    count = 0
    # (a list only compared with - `list(words) == ["resume", NAME, "--restart", ...]`, reading what a refusal said
    # to run - sends nothing)
    compared = {id(side) for node in ast.walk(tree) if isinstance(node, ast.Compare)
                for side in (node.left, *node.comparators)}
    for node in ast.walk(tree):
        if isinstance(node, ast.List) and id(node) not in compared:
            parts = node.elts
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", None)) in CALLS:
            parts = node.args
        else:
            continue
        count += sum(1 for part in parts if isinstance(part, ast.Constant) and part.value in SENT_WORDS)
    return count


def test_no_app_code_sends_a_resume_or_a_restart_except_the_reviewed_senders():
    app = pathlib.Path(canary_pause.__file__).parent
    found = {}
    for path in sorted(app.glob("*.py")):
        count = senders(ast.parse(path.read_text(encoding="utf-8")))
        if count:
            found[path.name] = count
    reviewed = {name: count for name, count in REVIEWED.items() if count}
    assert found == reviewed, ("a new place sends resume / --restart: route it through canary_pause (instead, first, "
                               "resume) or restart_question, add its forcing test, then its count here\n"
                               f"{sorted(set(found.items()) ^ set(reviewed.items()))}")
