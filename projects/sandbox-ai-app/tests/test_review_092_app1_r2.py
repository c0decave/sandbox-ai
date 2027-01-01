"""Review 0.2.92, area app1 (desktop app: Sessions, Terminals/tabs, start page, limits, monitor, hosts, window), round 2:
regression tests of what it found (docs/reviews/092/app1-r2.md)."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, state, widgets  # noqa: E402
from test_hosts_page import choose  # noqa: E402
from test_start_merge_page import end_window, make_window, typed  # noqa: E402
from test_terminal_reopen import running, sai, stub_web, terminal  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def hosts_env(tmp_path, monkeypatch):
    """test_hosts_page's env: its own XDG folders, every question answered, background work done at once."""
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "background", lambda function, *args, done, **kw: done(function(*args), None))
    import sandbox_ai_app.hosts_page as hp
    monkeypatch.setattr(hp, "background", lambda function, *args, done, **kw: done(function(*args), None))
    monkeypatch.setattr(hp.Task, "call_watched", lambda task, sai, function, done, *a, **kw: done(function(), None)
                        or True)
    return tmp_path


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    """test_start_merge_page's window (the real one, offscreen; a start goes to window.started)."""
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    w = make_window(monkeypatch)
    yield w
    end_window(w)


# -- F1: the Hosts page's Update of a host whose own update refused an older release (hosts update's "fix": "downgrade")

DOWNGRADE = {"name": "ct1", "before": "0.2.92", "after": None, "changed": False, "fix": "downgrade",
             "error": "ct1: sandbox-ai 0.2.91 is older than the installed 0.2.92, although the source lists it as the "
                      "newest release and a newer one was seen there before (an old release served again?); nothing "
                      "updated; sandbox-ai hosts update ct1 --allow-downgrade installs it anyway"}


def hosts_page(monkeypatch, answers, asked):
    from sandbox_ai_app.hosts_page import HostsPage
    sai = backend.SandboxAI()
    if not sai.hosts_supported():
        pytest.skip("this sandbox-ai has no hosts")
    sai.host_add("ct1", "admin@192.0.2.10", 22, "", "")
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {
        "ct1": {"version": "0.2.92", "available": None, "update": None, "kind": "user"}})
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120: (0, "{}", ""))

    def host_update(name, sudo=None, from_here=False, installation=None, allow_downgrade=False):
        asked.append((name, from_here, allow_downgrade))
        return answers.pop(0)
    monkeypatch.setattr(sai, "host_update", host_update)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = HostsPage(sai, lambda argv, title: None)
    choose(page, "ct1")
    return page


def test_an_older_release_refused_is_offered_in_place_and_installed_once_asked(qapp, hosts_env, monkeypatch):
    """F1: `hosts update` hands the host's --allow-downgrade on since 0.2.92 (its answer "fix": "downgrade", asked on
    a terminal by the CLI); the Hosts page showed "... sandbox-ai hosts update ct1 --allow-downgrade installs it
    anyway" - a line to copy, no button. Asked now (No/Cancel first), and done in place with --allow-downgrade."""
    asked = []
    page = hosts_page(monkeypatch, [dict(DOWNGRADE), {"name": "ct1", "before": "0.2.92", "after": "0.2.91",
                                                      "changed": True, "error": None, "notes": []}], asked)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.update_host()
    assert asked == [("ct1", False, False), ("ct1", False, True)], asked
    title, text, _ = widgets.SHOWN[-1]
    assert "0.2.91" in text and "--allow-downgrade" not in text, text
    assert "ct1: 0.2.92 -> 0.2.91" in page.updates.toPlainText()
    assert "--allow-downgrade" not in page.updates.toPlainText()
    page.close()


def test_an_older_release_refused_and_declined_is_not_installed(qapp, hosts_env, monkeypatch):
    asked = []
    page = hosts_page(monkeypatch, [dict(DOWNGRADE)], asked)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.update_host()
    assert asked == [("ct1", False, False)], "never a downgrade the human did not choose"
    assert "ct1: not updated" in page.updates.toPlainText()
    page.close()


def test_update_all_asks_once_for_the_hosts_that_refused_an_older_release(qapp, hosts_env, monkeypatch):
    """F1 with several hosts (Update all): their refusals are collected and asked once at the end, as this machine's
    copy is for the hosts without a published release; then those hosts again with --allow-downgrade."""
    asked = []
    two = dict(DOWNGRADE, name="ct2", error=DOWNGRADE["error"].replace("ct1", "ct2"))
    page = hosts_page(monkeypatch, [dict(DOWNGRADE), two,
                                    {"name": "ct1", "before": "0.2.92", "after": "0.2.91", "changed": True,
                                     "error": None, "notes": []},
                                    {"name": "ct2", "before": "0.2.92", "after": "0.2.91", "changed": True,
                                     "error": None, "notes": []}], asked)
    page.sai.host_add("ct2", "admin@192.0.2.11", 22, "", "")
    page.load_hosts()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.update_all()
    qapp.processEvents()
    assert asked == [("ct1", False, False), ("ct2", False, False), ("ct1", False, True), ("ct2", False, True)], asked
    questions = [text for title, text, _ in widgets.SHOWN if "older" in text]
    assert len(questions) == 1 and "ct1" in questions[0] and "ct2" in questions[0], widgets.SHOWN
    assert "--allow-downgrade" not in page.updates.toPlainText()
    assert "ct2: 0.2.92 -> 0.2.91" in page.updates.toPlainText()
    page.close()


def test_host_update_passes_allow_downgrade(monkeypatch):
    sai = backend.SandboxAI()
    seen = []
    monkeypatch.setattr(sai, "call", lambda *args, timeout=0: seen.append(args) or (0, "[{}]", ""))
    sai.host_update("ct1", allow_downgrade=True)
    assert "--allow-downgrade" in seen[-1] and "--json" in seen[-1]
    sai.host_update("ct1")
    assert "--allow-downgrade" not in seen[-1]
    with pytest.raises(ValueError):
        sai.host_update("ct1", from_here=True, allow_downgrade=True)


# -- F2: the kept tabs of a host that did not answer at the app's start -----------------------------------------------

def test_the_kept_tabs_of_a_host_that_did_not_answer_stay_kept(terminal, stub_web, sai, tmp_path, monkeypatch, wait):
    """F2: at the app's start a host that did not answer (a laptop off the VPN) got nothing said of its kept tabs - and
    the next save of the tabs (at once, after the other tabs were attached) wrote the list without them: at the next
    start, with the host back, its sessions' tabs were never attached again."""
    store = state.State(tmp_path / "state.json")
    far = {"host": "ct1", "name": "far", "title": "ct1: far"}
    store.data["terminal-tabs"] = [far, {"host": "local", "name": "web", "title": "web"}]
    sai.listed = [running("web")]

    def host_run(name, *args, timeout=120):
        if name == "ct1":
            return 255, "", "ssh: connect to host ct1: Connection refused"
        return 0, json.dumps(sai.listed), ""
    monkeypatch.setattr(sai, "host_run", host_run)
    page = terminal.TerminalsPage(stub_web, sai=sai)
    page.store = store
    done = []
    page.reopen(everything=False, done=lambda opened, skipped: done.append((opened, skipped)))
    assert wait(lambda: done and page.tabs.count() == 1, 20)
    qapp = QtWidgets.QApplication.instance()
    for _ in range(5):
        qapp.processEvents()
    page.save_tabs()
    kept = store.data["terminal-tabs"]
    assert far in kept, kept
    assert any(entry.get("name") == "web" for entry in kept)
    page.store = None
    page.close_all()
    page.deleteLater()


# -- F3: Start of the Expert view while what it shows cannot be read ----------------------------------------------

@pytest.mark.parametrize("field", ["arguments", "line"])
def test_a_start_whose_line_or_arguments_cannot_be_read_does_not_start_something_else(window, qapp, field, tmp_path):
    """F3: the agent's arguments with a quotation mark not closed (`Don't touch prod` typed as they are), or a command
    line that cannot be read: the note below the line said so - and Start started the board's start before it
    (without those arguments, with the old value): another start than the one on screen. Now not started; said."""
    expert = window.launch
    project = tmp_path / "project"
    project.mkdir()
    window.show()
    window.show_page("launch")
    typed(window, f"sandbox-ai claude --offline --memory 2g -w {project}")
    qapp.processEvents()
    if field == "arguments":
        expert.agent_args.setText("--append-system-prompt Don't touch prod")
    else:
        typed(window, f"sandbox-ai claude --offline --memory '4g -w {project}")
    qapp.processEvents()
    before = len(window.started)
    assert expert.start(embedded=False) is False
    assert len(window.started) == before, window.started[-1:]
    assert "quotation mark" in expert.line_note.text()
    assert any("quotation mark" in text for _title, text, _ in widgets.SHOWN[-1:]), widgets.SHOWN[-1:]
    # mended: it starts
    if field == "arguments":
        expert.agent_args.setText("--append-system-prompt \"Don't touch prod\"")
    else:
        typed(window, f"sandbox-ai claude --offline --memory 4g -w {project}")
    qapp.processEvents()
    assert expert.start(embedded=False) is True
    assert len(window.started) == before + 1
    argv = window.started[-1]
    assert ("Don't touch prod" in argv) if field == "arguments" else ("4g" in argv), argv


# -- F4: Close tab of a running session whose panes or shells still run a command ------------------------------------

def test_closing_a_running_sessions_tab_names_the_shells_that_end_with_it(terminal, stub_web, sai, tmp_path,
                                                                          monkeypatch, qapp, wait):
    """F4: the tab of a running session asks Close tab (it runs on) / Stop session / Cancel - and said nothing of the
    shells running in its panes (a build in a sandbox shell beside the agent, a host shell): Close tab ended them
    with the tab. They are named in the question now (as a tab of a session that ended asks about them)."""
    from sandbox_ai_app import host_shell as H
    from test_host_shell_in_tab import agent_tab
    from test_terminal_panes import split
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = terminal.TerminalsPage(stub_web, sai=sai)
    try:
        view = agent_tab(page, sai)
        tree = split(page, wait, view, "Split right", 2)
        pane = tree.terminals()[1]
        assert wait(lambda: pane.running, 20)
        monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # Cancel
        page.close_tab(page.tabs.indexOf(view))
        title, text, _ = widgets.SHOWN[-1]
        assert title == "Close terminal" and "keeps running" in text
        assert H.of(pane).title() in text, text
        assert page.tabs.indexOf(view) >= 0 and pane.running, "Cancel: nothing ends"
    finally:
        page.close_all()
        page.deleteLater()
