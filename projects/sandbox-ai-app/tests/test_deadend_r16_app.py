"""Dead-end round R16 (second pass through the app's pages A: window, notices, Projects, Board, Terminals, Sessions):
what greyed an entry with no way on is now offered in place - offscreen, through the menus' own entries."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, terminal_entries, widgets  # noqa: E402
from test_terminal_reopen import attached, running, sai, stub_web, terminal  # noqa: E402,F401
from test_terminal_tab_session import page  # noqa: E402,F401


@pytest.mark.parametrize("host", ["local", "ct1"])
def test_open_shell_of_an_orphaned_session_opens_it(qapp, host):
    """An orphaned session (its supervisor gone, its pod on): `sandbox-ai shell NAME` opens a shell there (R12) - the
    tab's Open shell was greyed "Only while the session runs" with nothing to press."""
    instance = backend.Instance("session", "session:web", "web", session="web", state="orphaned", host=host)
    opened = []
    tab = terminal_entries.TabEntries()
    tab.sessions_page = lambda: type("Page", (), {"instances": {instance.key: instance}})()
    tab.shell_request = opened.append
    text, enabled, why, callback = tab.shell_entry(instance)
    assert enabled, why
    parent = QtWidgets.QWidget()
    menu = widgets.context_menu(parent, [tab.shell_entry(instance)])
    menu.actions()[0].trigger()
    assert [found.name for found in opened] == ["web"]


def test_cmd_w_on_macos_closes_the_tab_of_a_running_session_asking_first(qapp, monkeypatch, request):
    """macOS: Cmd+W (Qt's Ctrl+W there) never reaches a program in a terminal - it is the Mac's close-the-tab key. It
    did nothing at all while the tab's session ran (the shortcut was given up for the terminal, as Ctrl+W must be on
    Linux): now it closes the current tab there, with the question a running tab gets (Close tab / Stop session /
    Cancel). On Linux Ctrl+W stays the terminal's while the session runs."""
    terminal = request.getfixturevalue("terminal")
    page = request.getfixturevalue("page")
    sai = request.getfixturevalue("sai")
    from conftest import open_tab
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # (Cancel)
    open_tab(page, sai.command("attach", "web"), "web")
    page.update_close_key()
    assert page.close_key.isEnabled() is False, "Linux: Ctrl+W is the terminal's while it runs"
    monkeypatch.setattr(terminal.sys, "platform", "darwin")
    page.update_close_key()
    assert page.close_key.isEnabled(), "macOS: Cmd+W is the page's"
    shown = len(widgets.SHOWN)
    page.close_key.activated.emit()
    assert len(widgets.SHOWN) == shown + 1 and widgets.SHOWN[-1][0] == "Close terminal", "asked first"
    assert page.tabs.count() == 1, "Cancel: the tab stays"


def test_a_notification_s_name_answer_that_is_refused_opens_its_question(qapp, monkeypatch):
    """A notification's "Allow the name" refused (the name cannot be allowed with that scope): the notice that says
    why had no way on, the other refusals' notices open the question on the Approvals page - now it does too."""
    from sandbox_ai_app import pages, ui_window_notices
    shown, opened = [], []

    class Approvals:
        questions = {"q1": ("run", object())}

        def settled(self, key):
            return False

        def answer_rules(self, entry):
            return {"allow": None, "block": None, "deny": None}

        def scope_refused(self, entry, scope):
            return None

    window = type("Window", (), {})()
    window.approvals = Approvals()
    window.notify = lambda title, text, level="warning", action=None: shown.append((title, text, action))
    window.open_question = opened.append
    monkeypatch.setattr(pages, "name_refused", lambda page, entry, scope: "Offered on a question only.")
    ui_window_notices.WindowNoticesMixin.answer_question(window, "q1", "allow", "run", name=True)
    (title, text, action), = shown
    assert title == "Not answered" and action is not None, "said with nothing to press"
    action[1]()
    assert opened == ["q1"]


@pytest.mark.parametrize("host", ["local", "ct1"])
def test_a_tab_s_while_it_runs_entries_of_an_orphaned_session_offer_its_restart(qapp, monkeypatch, host):
    """A terminal tab's Add folder… and the While it runs entries of an orphaned session (its supervisor gone): greyed
    "Only while the session runs" with nothing to press - now the click offers the one restart."""
    from sandbox_ai_app import restart_question
    instance = backend.Instance("session", "session:web", "web", session="web", state="orphaned", host=host)
    tab = terminal_entries.TabEntries()
    tab.sessions_page = lambda: type("Page", (), {"instances": {instance.key: instance}})()
    tab.workspace_request = lambda found: None
    restarted = []
    monkeypatch.setattr(restart_question, "restart_now", lambda parent, sai, where, name, *a, **kw: restarted.append(
        (where, name)))
    parent = QtWidgets.QWidget()
    parent.sai = type("Sai", (), {"secrets_unlock": lambda self: None})()
    text, enabled, why, callback = tab.workspace_entry(instance)
    assert not enabled
    fix = widgets.entry_fix(parent, text, why, callback)
    assert fix is not None, "greyed with nothing to press: " + why
    fix()
    assert restarted == [(host, "web")]


def test_restart_on_the_tab_of_an_orphaned_session_restarts_it(page, sai, wait, monkeypatch):
    """The tab menu's Restart of an orphaned session (its supervisor gone) ran the tab's attach again - no restart -
    while its words said Restart: it is `sandbox-ai resume NAME --restart` now (its pod ended, started again), as for a
    running one, then attached again in its place."""
    from conftest import open_tab
    from test_terminal_reopen import attached as attached_tabs
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    view = open_tab(page, sai.command("attach", "web"), "web")
    page.sessions.instances["session:web"].state = "orphaned"
    assert page.restart(view)
    assert wait(lambda: ("local", ("resume", "--restart", "web")) in sai.asked, 10), sai.asked
    assert wait(lambda: page.tabs.widget(0) is not view, 10)
    assert attached_tabs(page)[0] == ("web", ("here", "web"))
