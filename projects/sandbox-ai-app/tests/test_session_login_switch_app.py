"""Login… of a Claude start (user 2026-12-29: "a new setup token and a restart, and it still takes the old one: how do
I give it the other token, in the app - right click on the terminal?"): on the right click of its terminal tab and of
its row on the Sessions page; which login it uses now (a fingerprint, never a token), the one chosen shown, asked and
given with the fingerprint shown, the agent started again where the login needs it - on this machine and on a host
alike. No dead end: no setup token kept - asked for and kept first (on standard input); a start that cannot take it
while it runs - the one restart question. The Credentials page keeps or replaces the setup token."""
import inspect
import json
import types

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, restart_question, session_login_switch as S, terminal_entries, widgets  # noqa: E402

KEPT = {"fingerprint": "abcdef12", "stored": "2026-12-20", "ends_about": "2027-12-20"}
CENTRAL = {"claude": {"kind": "subscription", "fingerprint": "11112222", "account": {"email": "user@example.org"}}}


def rows(uses="file"):
    """`login --status --sessions --json` of a host: the session web (its login file, or a token before it) and
    another Claude session donor."""
    web = {"name": "web", "agent": "claude", "state": "running", "login": True, "uses": uses,
           "info": {"kind": "subscription", "fingerprint": "33334444", "account": {"email": "user@example.org"}},
           "token": {"fingerprint": "99990000", "kind": "setup-token", "central": False} if uses == "token" else None}
    donor = {"name": "donor", "agent": "claude", "state": "stopped", "login": True, "uses": "file",
             "info": {"kind": "subscription", "fingerprint": "55556666", "account": {}}}
    return [web, donor]


class Sai:
    """What the flow runs: recorded, answered from ANSWERS ({first words: (status, out, err) or a function})."""

    def __init__(self, token=KEPT, uses="file"):
        self.ran, self.inputs, self.answers = [], [], {}
        self.data = {"sessions": rows(uses), "central": CENTRAL, "claude_setup_token": token}
        self.restarted = []

    def session_logins(self, host):
        self.ran.append((host, "login", "--status", "--sessions", "--json"))
        return json.loads(json.dumps(self.data))

    def host_run(self, host, *args, timeout=120, input=None, limit=None):
        self.ran.append((host, *args))
        if input is not None:
            self.inputs.append(input)
        for prefix, answer in self.answers.items():
            if tuple(args[:len(prefix)]) == prefix:
                return answer(args) if callable(answer) else answer
        return 0, "{}", ""

    def too_old_text(self, host, result, command):
        return None

    def command(self, *words):  # (the restart's terminal tab: what it runs)
        return ["sandbox-ai", *words]

    def host_terminal(self, host, *words):
        return ["sandbox-ai", "hosts", "run", host, "--", *words]

    def secrets_unlock(self, *args, **kw):  # (what unlock_offer.sai_of knows a SandboxAI by)
        return None

    def host_agent_restart(self, host, start):
        self.restarted.append((host, start))
        return {"message": "restarted"}


def preview(token=False, stopped=False, current="33334444"):
    return {"agent": "claude", "run": {"name": "web", "id": "web", "state": "stopped" if stopped else "running"},
            "source": "the central setup token" if token else "the central login",
            "login": {"kind": "setup-token" if token else "subscription",
                      "fingerprint": "abcdef12" if token else "11112222"},
            "current": {"fingerprint": current}, "same": False, "same_account": False, "reads_again": not token,
            "stopped": stopped, "uses": "file", "restart": not stopped}


class Page(QtWidgets.QWidget):
    """The Sessions page as the flow needs it: its sai and the restart's terminal tab."""

    def __init__(self, sai):
        super().__init__()
        self.sai, self.tabs = sai, []

    def terminal(self, argv, title, embedded=False):
        self.tabs.append((argv, title))

    login_entry = lambda self, instance: S.entry(self, instance)  # noqa: E731 - session_components' own


def start(host="local", state="running", kind="session", agent="claude"):
    return backend.Instance(kind, f"{kind}:web", "web", run="claude-1a2b", session="web", state=state, agent=agent,
                            host=host)


@pytest.fixture
def world(qapp, monkeypatch):
    asked, shown = [], []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])

    def ask(parent, action, title, text, accept, **kw):
        asked.append((action, text))
        return True
    monkeypatch.setattr(S, "ask_first", ask)
    monkeypatch.setattr(restart_question, "ask_first", ask)
    monkeypatch.setattr(S, "warn", lambda parent, title, text, **kw: shown.append(("warn", text)))
    from sandbox_ai_app import short_notices
    monkeypatch.setattr(short_notices, "short_notice", lambda parent, title, text, **kw: shown.append(("note", text)))
    yield types.SimpleNamespace(asked=asked, shown=shown)
    for _ in range(5):
        widgets.ThreadCall.wait_all(30)
        qapp.processEvents()


def dialogs(monkeypatch, cls, fill):
    def run(dialog):
        fill(dialog)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(cls, "exec", run)


def pick(key):
    def fill(dialog):
        offered = [dialog.choice.itemData(i) for i in range(dialog.choice.count())]
        assert key in offered, offered
        dialog.choice.setCurrentIndex(offered.index(key))
        # (read here: the dialog is dropped once the flow is back in the event loop)
        fill.current, fill.restart = dialog.current.text(), dialog.restart.isVisibleTo(dialog)
        fill.offered = [dialog.choice.itemText(i) for i in range(dialog.choice.count())]
    return fill


def gives(sai):
    return [args for args in sai.ran if args[1:3] == ("login", "give")]


def test_a_claude_start_has_login_on_its_row_and_on_its_terminal_tab_greyed_where_it_takes_none(qapp):
    page = Page(Sai())
    assert S.entry(page, start())[:2] == ("Login…", True)
    assert S.entry(page, start(state="stopped"))[1] is True, "a kept session that is stopped: for its next start"
    stopped_run = S.entry(page, start(state="stopped", kind="run"))
    assert stopped_run[1] is False and stopped_run[2]
    assert S.entry(page, start(agent="codex")) is None, "another agent: no entry"

    class Tab(terminal_entries.TabEntries):
        pass
    tab = Tab()
    tab.sessions_page = lambda: page
    assert tab.login_entry(start())[0] == "Login…"
    tab.sessions_page = None
    assert tab.login_entry(start()) is None
    from sandbox_ai_app import session_components, terminal, ui_sessions_actions
    assert "self.login_entry(instance)" in inspect.getsource(terminal.TerminalsPage.tab_actions)
    assert "self.login_entry(self.current())" in inspect.getsource(ui_sessions_actions)
    assert hasattr(session_components.SessionComponents, "login_entry")


@pytest.mark.parametrize("host", ["local", "ct1"])
def test_the_setup_token_is_shown_asked_and_given_with_its_fingerprint_on_the_start_s_host(world, wait, monkeypatch,
                                                                                         host):
    sai = Sai()
    sai.answers[("login", "give")] = lambda args: (0, json.dumps(
        preview(token=True) if "--dry-run" in args else {"given": True, "restarted": False, "notes": []}), "")
    fill = pick("token")
    dialogs(monkeypatch, S.LoginSwitchDialog, fill)
    page = Page(sai)
    page.login_entry(start(host=host))[3]()
    assert wait(lambda: len(gives(sai)) == 2 and world.shown, 30), (sai.ran, world.shown)
    assert "its login file (33334444)" in fill.current, "what it uses now, by fingerprint"
    offered = fill.offered
    assert any("abcdef12" in text for text in offered) and any("donor" in text for text in offered)
    assert not any("web" in text for text in offered), "not its own login"
    assert gives(sai) == [(host, "login", "give", "web", "claude", "--setup-token", "--dry-run", "--json"),
                          (host, "login", "give", "web", "claude", "--setup-token", "--yes", "--expect=abcdef12",
                           "--restart", "--json")]
    question = next(text for action, text in world.asked if action == "login-give")
    assert "the central setup token" in question and "abcdef12" in question and "33334444" in question
    assert question.startswith("On ct1") == (host == "ct1")
    assert world.shown[-1][0] == "note" and "has the claude login now" in world.shown[-1][1]


def test_no_setup_token_kept_it_is_asked_for_and_kept_first_on_standard_input(world, wait, monkeypatch):
    sai = Sai(token=None)
    sai.answers[("login", "claude", "--setup-token")] = (0, "Kept the Claude setup token, fingerprint abcdef12.\n", "")
    sai.answers[("login", "give")] = lambda args: (0, json.dumps(
        preview(token=True) if "--dry-run" in args else {"given": True, "restarted": False, "notes": []}), "")
    dialogs(monkeypatch, S.LoginSwitchDialog, pick("token"))
    token = "sk-ant-oat01-" + "z" * 40  # (no real token)
    dialogs(monkeypatch, S.TokenDialog, lambda dialog: dialog.value.setText(token))
    page = Page(sai)
    page.login_entry(start())[3]()
    assert wait(lambda: len(gives(sai)) == 2, 30), (sai.ran, world.shown)
    kept = [args for args in sai.ran if args[1:4] == ("login", "claude", "--setup-token")]
    assert kept == [("local", "login", "claude", "--setup-token")] and sai.inputs == [token + "\n"]
    assert not any(token in " ".join(map(str, args)) for args in sai.ran), "never an argument"


def test_a_start_that_cannot_take_it_while_it_runs_gets_the_one_restart_question(world, wait, monkeypatch):
    sai = Sai()
    sai.answers[("login", "give")] = lambda args: (0, json.dumps(preview(token=True)), "") if "--dry-run" in args \
        else (1, "", "sandbox-ai login: web cannot be switched to the setup token while it runs: it runs without the "
                     "connection proxy; start it again with it: sandbox-ai resume web --restart --auth-setup-token\n")
    dialogs(monkeypatch, S.LoginSwitchDialog, pick("token"))
    page = Page(sai)
    page.login_entry(start())[3]()
    assert wait(lambda: page.tabs, 30), (sai.ran, world.shown, world.asked)
    assert [action for action, _ in world.asked] == ["login-give", "start-restart"]
    assert page.tabs[0][0][-4:] == ["resume", "web", "--restart", "--auth-setup-token"]


def test_back_to_a_login_file_its_agent_is_started_again_when_it_needs_it(world, wait, monkeypatch):
    sai = Sai(uses="token")
    sai.answers[("login", "give")] = lambda args: (0, json.dumps(
        preview() if "--dry-run" in args else {"given": True, "restart_needed": True, "restarted": False,
                                               "notes": []}), "")
    fill = pick("central")

    def no_restart(dialog):
        fill(dialog)
        dialog.restart.setChecked(False)
    dialogs(monkeypatch, S.LoginSwitchDialog, no_restart)
    page = Page(sai)
    page.login_entry(start())[3]()
    assert wait(lambda: sai.restarted, 30), (sai.ran, world.shown, world.asked)
    assert "an older setup token (99990000; the central one is abcdef12)" in fill.current
    assert gives(sai)[1] == ("local", "login", "give", "web", "claude", "--yes", "--expect=11112222", "--json")
    assert [action for action, _ in world.asked] == ["login-give", "agent-restart"]
    assert sai.restarted == [("local", "web")]


def test_a_stopped_session_takes_it_at_its_next_start(world, wait, monkeypatch):
    sai = Sai()
    sai.data["sessions"][0]["state"] = "stopped"  # (as login --status --sessions says it of a stopped one)
    sai.answers[("login", "give")] = lambda args: (0, json.dumps(
        preview(stopped=True) if "--dry-run" in args else {"given": True, "saved": True, "notes": []}), "")
    fill = pick("session:donor")
    dialogs(monkeypatch, S.LoginSwitchDialog, fill)
    page = Page(sai)
    page.login_entry(start(state="stopped"))[3]()
    assert wait(lambda: world.shown, 30), (sai.ran, world.asked)
    assert not fill.restart, "no agent to start again: it is stopped"
    assert gives(sai)[1] == ("local", "login", "give", "web", "claude", "--from-session=donor", "--yes",
                             "--expect=11112222", "--json")
    assert "takes it at its next start" in next(text for action, text in world.asked if action == "login-give")
    assert "takes it at its next start" in world.shown[-1][1]


def test_the_credentials_page_replaces_a_kept_setup_token_only_after_a_yes(world, wait, monkeypatch):
    sai = Sai()
    sai.answers[("login", "--status", "--json")] = (0, json.dumps({"claude_setup_token": KEPT}), "")
    sai.answers[("login", "claude", "--setup-token")] = (0, "Kept the Claude setup token, fingerprint 0f0f0f0f.\n", "")
    dialogs(monkeypatch, S.TokenDialog, lambda dialog: dialog.value.setText("sk-ant-oat01-" + "y" * 40))
    message, kept = QtWidgets.QLabel(), []
    S.keep_token(None, sai, "ct1", then=kept.append, message=message)
    assert wait(lambda: kept, 30), (sai.ran, world.shown, message.text())
    assert kept == ["0f0f0f0f"] and [action for action, _ in world.asked] == ["setup-token-replace"]  # (the web's action for it too)
    assert "abcdef12" in world.asked[0][1] and world.asked[0][1].startswith("On ct1")
    assert ("ct1", "login", "claude", "--setup-token") in sai.ran
    dialog = S.TokenDialog(None, "local")
    dialog.value.setText("two words")
    dialog.check()
    assert dialog.result() != QtWidgets.QDialog.DialogCode.Accepted and dialog.problem.text()
    from sandbox_ai_app import credentials_page
    assert "keep_setup_token" in inspect.getsource(credentials_page.CredentialsPage)


def test_the_board_s_login_from_offers_the_setup_token_and_keeps_one_first_when_none_is(world, wait, monkeypatch):
    """Login from › Claude setup token on the Board (a new start): --auth-setup-token; none kept on the board's
    host - the token is asked for and kept there first (no command to type), then chosen."""
    from sandbox_ai_app import board as B, board_view as F  # (its parts run in its namespace: board_view_02_findings)
    assert ("token", "Claude setup token") in B.LOGIN_CHOICES
    props = {"--auth-from-session": "web"}
    B.set_login_choice(props, "token")
    assert props == {"--auth-setup-token": True} and B.login_choice(props) == "token"
    B.set_login_choice(props, "central")
    assert props == {}

    class Board:
        def __init__(self):
            self.home = types.SimpleNamespace(props={})

        def node(self, node_id):
            return self.home

    class View(QtWidgets.QWidget, F.BoardFindingsMixin):
        def __init__(self, sai):
            super().__init__()
            self.sai, self.board, self.loaded = sai, Board(), []
            self.session_login_data = {"ct1": {"sessions": [], "central": {}, "claude_setup_token": None}}
            self.inspect_timer = types.SimpleNamespace(start=lambda: None)

        def host(self):
            return "ct1"

        def change(self, title, update):
            update()

        def load_session_logins(self, host, now=False):
            self.loaded.append(host)
    sai = Sai(token=None)
    sai.answers[("login", "claude", "--setup-token")] = (0, "Kept the Claude setup token, fingerprint abcdef12.\n", "")
    dialogs(monkeypatch, S.TokenDialog, lambda dialog: dialog.value.setText("sk-ant-oat01-" + "w" * 40))
    view = View(sai)
    view.choose_setup_token("home")
    assert wait(lambda: view.board.home.props, 30), (sai.ran, world.shown)
    assert view.board.home.props == {"--auth-setup-token": True} and view.loaded == ["ct1"]
    assert [args for args in sai.ran if args[1:3] == ("login", "claude")] == [("ct1", "login", "claude",
                                                                                "--setup-token")]
    problems = B.model_source_problems(None, types.SimpleNamespace(first=lambda kind: None), "codex",
                                       {"--auth-setup-token": True})
    assert problems and "Claude Code's" in problems[0].text


@pytest.mark.parametrize("host", ["local", "ct1"])
@pytest.mark.parametrize("state", ["paused", "orphaned"])
def test_login_of_a_paused_or_orphaned_session_resumes_it_after_one_question_then_goes_on(world, wait, monkeypatch,
                                                                                          host, state):
    """Dead-end round R16: Login… of a paused or orphaned session was greyed ("Only while the session runs") with
    nothing to press: the menu entry's click (widgets.entry_fix, the right click's own) asks once, resumes it on its
    host - paused: sandbox-ai resume there; orphaned: the Sessions page's own Resume (its HOME's review, its
    terminal) - then Login… goes on, with the state it has then."""
    from sandbox_ai_app import again, live_fixes
    sai = Sai()
    page = Page(sai)
    resumed, instance = [], start(host=host, state=state)
    page.session = lambda action, which: resumed.append((action, which.name, which.host))
    page.runs_now = lambda which: bool(resumed)
    entry = S.entry(page, instance)
    assert entry[0] == "Login…" and entry[1] is False and entry[2]
    went_on = []
    monkeypatch.setattr(live_fixes, "choose", lambda parent, title, text, choices, **kw: "do")
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, **kw: "do")
    monkeypatch.setattr(again, "after_resume", lambda name, host_, then: then)
    fix = widgets.entry_fix(page, entry[0], entry[2], lambda: went_on.append(True))
    assert fix is not None, "greyed with nothing to press: " + entry[2]
    fix()
    wait(lambda: went_on)
    if state == "paused":
        assert (host, "resume", "web") in sai.ran
    else:
        assert resumed == [("resume", "web", host)], "the Sessions page's own Resume"
    # Login… itself then: the dialog says what the session is now (it runs: the restart choice is offered)
    sai.data["sessions"][0]["state"] = "running"
    fill = pick("central")
    dialogs(monkeypatch, S.LoginSwitchDialog, fill)
    monkeypatch.setattr(S, "preview", lambda *args: None)
    S.switch(page, sai, instance)
    wait(lambda: hasattr(fill, "restart"))
    assert fill.restart is True


CANARY = "credentials/aws opened by cat (pid 4711)"
REFUSAL = (f"sandbox-ai: web is paused by a canary (a planted credential was read or sent: {CANARY}): to resume it is "
           "your answer alone, never a flag's or a script's - asked on a terminal; or continue it first with: "
           "sandbox-ai canaries resume web (end it instead: sandbox-ai stop web)")


@pytest.fixture
def canary(monkeypatch):
    """The canary's own question (canary_pause.resume: widgets.ask_first "canary-resume") answered by YES, recorded;
    the canary's state of the app cleared before and after."""
    from sandbox_ai_app import canary_pause
    state = types.SimpleNamespace(yes=True, asked=[])

    def ask(parent, action, title, text, accept, **kw):
        state.asked.append((action, text))
        return state.yes
    monkeypatch.setattr(widgets, "ask_first", ask)
    for kept in (canary_pause.ANSWERED, canary_pause.SEEN, canary_pause.MET):
        kept.clear()
    yield state
    for kept in (canary_pause.ANSWERED, canary_pause.SEEN, canary_pause.MET):
        kept.clear()


def canary_sai(refuses):
    """A Sai whose give with --restart sandbox-ai refuses for a canary's pause while REFUSES[0]; `canaries resume`
    (sai.canary_resume) takes the pause off."""
    sai = Sai()

    def give(args):
        if "--dry-run" in args:
            return 0, json.dumps(preview(token=True)), ""
        return (1, "", REFUSAL + "\n") if refuses[0] else (0, json.dumps({"given": True, "restarted": True}), "")
    sai.answers[("login", "give")] = give

    def canary_resume(host, run):
        sai.ran.append((host, "canaries", "resume", "--", run))
        refuses[0] = False
        return 0, "", ""
    sai.canary_resume = canary_resume
    return sai


def sent(sai):
    return [args for args in gives(sai) if "--yes" in args]


@pytest.mark.parametrize("host", ["local", "ct1"])
@pytest.mark.parametrize("yes", [True, False])
def test_a_give_with_its_restart_refused_for_a_canary_s_pause_is_the_canary_s_question_then_given_again(
        world, wait, monkeypatch, canary, host, yes):
    """The give's --restart restarts the agent: sandbox-ai refuses it for a start a canary paused since the row was
    read. Never the raw refusal: the canary's own question in its place (No first) on the start's host; yes:
    `canaries resume` there, then the give once more; no: nothing more is sent, it stays paused."""
    monkeypatch.setattr(widgets, "AUTO_FIX", True, raising=False)  # (a warning goes on to its fix, as with a human)
    monkeypatch.setattr(S, "warn", widgets.warn)  # (the real warning: its canary's question in its place)
    canary.yes = yes
    sai = canary_sai([True])
    dialogs(monkeypatch, S.LoginSwitchDialog, pick("token"))
    page = Page(sai)
    page.login_entry(start(host=host))[3]()
    assert wait(lambda: canary.asked, 30), (sai.ran, world.shown, widgets.SHOWN)
    assert [action for action, _ in canary.asked] == ["canary-resume"] and CANARY in canary.asked[0][1]
    if yes:
        assert wait(lambda: len(sent(sai)) == 2 and world.shown, 30), (sai.ran, world.shown)
        assert (host, "canaries", "resume", "--", "web") in sai.ran
        assert all(args[0] == host and "--restart" in args for args in sent(sai))
        assert "has the claude login now" in world.shown[-1][1]
    else:
        wait(lambda: False, 1)
        assert len(sent(sai)) == 1 and not any(args[1:3] == ("canaries", "resume") for args in sai.ran)


@pytest.mark.parametrize("host", ["local", "ct1"])
def test_a_give_with_its_restart_to_a_start_listed_as_paused_by_a_canary_asks_the_canary_s_question_first(
        world, wait, monkeypatch, canary, host):
    """A start last listed as paused by a canary (canary_pause.SEEN): its own question before the give's restart
    goes out (canary_pause.instead) - yes: resumed there, then given; never the restart sent first."""
    from sandbox_ai_app import canary_pause
    sai = canary_sai([True])
    dialogs(monkeypatch, S.LoginSwitchDialog, pick("token"))
    page = Page(sai)
    instance = start(host=host)  # (its entry read: what it says of its pause holds - then the list said the canary's)
    canary_pause.SEEN[(host, "web")] = "claude-1a2b"
    page.login_entry(instance)[3]()
    assert wait(lambda: len(sent(sai)) == 1 and world.shown, 30), (sai.ran, world.shown, canary.asked)
    assert [action for action, _ in canary.asked] == ["canary-resume"]
    resumed = sai.ran.index((host, "canaries", "resume", "--", "claude-1a2b"))
    assert resumed < sai.ran.index(sent(sai)[0]), "the canary's answer before the restart"
    assert "has the claude login now" in world.shown[-1][1]


SHADOW = {"variable": "CLAUDE_CODE_OAUTH_TOKEN", "file": "secrets give --env", "line": None, "real": True,
          "live": True}


def test_l4mp3_a_token_that_wins_is_named_and_taken_out_instead_of_has_the_login_now(world, wait, monkeypatch):
    """Auth review R2: the session's login file holds the central login already, but a token wins over it (given with
    secrets give --env, or in its ~/.claude/settings.json): Login… said "its login file" and, after the give that gave
    nothing, "web has the claude login now". Now what wins is named, and after a question taken out (--unshadow)."""
    sai = Sai()
    sai.data["sessions"][0]["shadows"] = [SHADOW]
    unshadowed = []
    sai.unshadow_session_login = lambda host, name, agent=None: unshadowed.append((host, name, agent)) or \
        {"removed": [SHADOW], "restarted": True, "notes": []}
    sai.answers[("login", "give")] = lambda args: (0, json.dumps(
        {**preview(), "shadows": [SHADOW]} if "--dry-run" in args else
        {"given": False, "shadows": [SHADOW], "notes": ["web has this login in its login file, but ... wins over it"]}),
        "")
    fill = pick("central")
    dialogs(monkeypatch, S.LoginSwitchDialog, fill)
    page = Page(sai)
    page.login_entry(start())[3]()
    assert wait(lambda: unshadowed and world.shown, 30), (sai.ran, world.shown, world.asked)
    assert "wins over its login file" in fill.current and "secrets give --env" in fill.current
    assert [action for action, _ in world.asked] == ["login-give", "login-unshadow"]
    assert "CLAUDE_CODE_OAUTH_TOKEN" in next(text for action, text in world.asked if action == "login-give")
    assert unshadowed == [("local", "web", "claude")]
    assert not any("has the claude login now" in text for _, text in world.shown), world.shown
    assert "Taken out of the HOME of web" in world.shown[-1][1]
