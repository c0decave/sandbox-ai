"""Board review 1, second half (the whole Board read end to end): each finding through its real entry point.

- Apply: a project file written but not trusted is said to be written (not "Not written").
- A typed --dns-lists together with --no-dns-lists is a finding (the launcher lets --no-dns-lists win).
"""
import json
import os

import pytest

from sandbox_ai_app import backend, board as B, i18n, widgets

from test_projects import close, env, make_window, project  # noqa: F401 - shared fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def sai():
    return backend.SandboxAI()


def test_a_trust_that_fails_after_the_write_is_said_as_written_not_trusted(env, monkeypatch):
    sai = backend.SandboxAI()
    folder = project(env, "p")

    def refuse(path, digest=None):
        raise OSError("the trust store is read-only")
    monkeypatch.setattr(sai.launcher, "trust_config", refuse)
    with pytest.raises(backend.WrittenNotTrusted) as caught:
        sai.write_project(folder, {"version": 1, "agent": "claude", "options": []})
    assert (folder / ".sandbox-ai.json").is_file()  # (it is there: the message may not say it is not)
    assert "trust store is read-only" in str(caught.value) and str(folder) in str(caught.value)


def test_apply_says_written_not_trusted_for_a_file_that_is_there(qapp, env, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    w = make_window(monkeypatch)
    try:
        page = w.board
        folder = project(env, "p")
        assert w.set_project(folder)

        def refuse(path, digest=None):
            raise OSError("the trust store is read-only")
        monkeypatch.setattr(w.sai.launcher, "trust_config", refuse)
        started = []
        page.applied(str(folder), None, backend.WrittenNotTrusted(f"{folder}/.sandbox-ai.json: read-only"),
                     then=lambda: started.append(1))
        titles = [shown[0] if isinstance(shown, (list, tuple)) else shown for shown in widgets.SHOWN]
        assert any(i18n.tr("Written, not trusted") in str(t) for t in widgets.SHOWN), widgets.SHOWN
        assert not any(i18n.tr("Not written") == t for t in titles)
        assert started == []  # (the start that needed it does not go on: the launcher would refuse the file)
    finally:
        close(w)


def test_dns_lists_with_no_dns_lists_is_a_finding(sai):
    board = B.from_argv(sai, "claude", ["--dns-lists", "ads", "--no-dns-lists"])
    found = [p for p in B.problems(sai, board) if "--no-dns-lists" in p.text]
    assert found and found[0].level == "warning"
    assert not [p for p in B.problems(sai, B.from_argv(sai, "claude", ["--no-dns-lists"])) if "--dns-lists" in p.text]
    assert not [p for p in B.problems(sai, B.from_argv(sai, "claude", ["--dns-lists", "ads"])) if "--dns-lists" in p.text]


def test_late_results_of_the_boards_reads_do_not_reach_a_deleted_page(qapp, sai, monkeypatch):
    """The Board's reads (the launcher's check, its kits, its LLM servers, a host's options) are started without an
    owner (they must not grey out the page): their late result is dropped once the page is gone."""
    import shiboken6
    from sandbox_ai_app import board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    calls = []
    monkeypatch.setattr(BV, "background", lambda function, *a, **k: calls.append(k["done"]))
    monkeypatch.setattr(sai, "has_kits_command", lambda: True)
    page.check()
    page.load_kit_inventory()
    page.load_llm_servers()
    page.read_host_options("lab", "claude", now=True)
    assert len(calls) == 4, calls
    shiboken6.delete(page)
    for done in calls:
        done([], None) if done is not calls[0] else done(None, RuntimeError("late"))
    assert page.kit_inventory is None and page.llm_servers is None and ("lab", "claude") not in page.host_failed


def test_a_start_on_a_host_of_an_untrusted_board_asks_once_for_one_start(qapp, sai, monkeypatch):
    """What the start waits for (a copied ruleset, a made image, a checked wildcard) starts it again from the top: the
    question "start it there as shown?" was asked each time it came round."""
    from sandbox_ai_app import board_view as BV
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        monkeypatch.setattr(page, "host", lambda: "lab")
        assert page.start_untrusted_on_host("/p/.sandbox-ai.json") and page.start_untrusted_on_host("/p/.sandbox-ai.json")
        assert len(widgets.SHOWN) == 1, widgets.SHOWN
        page.board.add("limits")  # (another board: asked again)
        assert page.start_untrusted_on_host("/p/.sandbox-ai.json") and len(widgets.SHOWN) == 2
    finally:
        page.deleteLater()


@pytest.mark.parametrize("fails", [False, True])
def test_a_start_while_the_ruleset_is_being_copied_waits_for_that_copy(qapp, sai, monkeypatch, fails):
    """The check (or an earlier Start) was copying the project's ruleset to the host: a Start meanwhile used to return
    without a word and never went on. It waits for that very copy, and says if it failed."""
    from sandbox_ai_app import board_view as BV
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        monkeypatch.setattr(page, "host", lambda: "lab")
        page.board.add("approvals", rules={"version": 1})
        sent = []
        monkeypatch.setattr(BV, "background", lambda function, *a, **k: sent.append(k["done"]))
        events = []
        page.send_rules("lab", then=lambda: events.append("check"))
        page.send_rules("lab", then=lambda: events.append("start"), starting=True)
        assert len(sent) == 1
        sent[0](None, OSError("no route")) if fails else sent[0]("/h/rules.json", None)
        if fails:
            assert events == [] and [t for t, _, _ in widgets.SHOWN] == [i18n.tr("Not started")]
        else:
            assert events == ["check", "start"]
    finally:
        page.deleteLater()


def test_remove_now_of_a_service_that_is_not_listed_on_the_sessions_page_says_so(qapp, sai):
    """Remove now of a service of a start the Sessions page does not list (yet) did nothing and said nothing (Add now
    says it)."""
    from sandbox_ai_app import board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.sessions_page = lambda: object()
        page.live_parts = {"host": "local", "path": "/p", "when": 0, "start": "s", "run": "r",
                           "data": {"start": "s", "run": "r"}}
        assert page.remove_now({"option": "--service", "value": "db:5432", "kind": "service"}) is False
        assert "s" in page.notice.text() and "Sessions page" in page.notice.text(), page.notice.text()
    finally:
        page.deleteLater()


def test_a_fix_plan_read_for_a_board_that_changed_meanwhile_is_not_said_to_be_no_fix(qapp, sai, monkeypatch):
    """The problem window's plan was dropped as stale and its place said "sandbox-ai has no fix of its own for this",
    which it had not looked for any more."""
    from sandbox_ai_app import board_problems as BP, board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        calls = []
        monkeypatch.setattr(BP, "background", lambda function, *a, **k: calls.append(k["done"]))
        window = BP.ProblemDetails(page, "a problem", None, launcher=True)
        assert len(calls) == 1
        page.board.add("limits")  # (the board is another one now)
        calls[0]({"fixes": []}, None)
        assert i18n.tr("sandbox-ai has no fix of its own for this: change the board as the description says.") \
            not in window.lacking.text()
        assert window.lacking.text() == i18n.tr("The board changed while this was read: open the problem again.")
        window.close()
    finally:
        page.deleteLater()


@pytest.mark.parametrize("state, said", [({"host": "local", "start": "s", "error": ValueError("host too old")},
                                          "host too old"), (None, "runs this project")])
def test_add_now_of_an_agent_says_why_when_the_running_start_could_not_be_asked(qapp, sai, state, said):
    """Add now / Remove now of a companion or helper looked up the running start's agents and, when that failed (a host
    too old, a refusal) or nothing ran any more, did nothing and said nothing."""
    from sandbox_ai_app import board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.sessions_page = lambda: object()
        page.live_parts = {"host": "local", "path": "/p", "when": 0, "start": "s", "run": "r",
                           "data": {"start": "s", "run": "r"}}
        page.look_up_live_agents = lambda then=None: then(state)
        for method in (page.add_now, page.remove_now):
            page.show_notice("")
            method({"option": "--with", "value": "codex", "kind": "companion", "add": True})
            assert said in page.notice.text(), (method.__name__, page.notice.text())
    finally:
        page.deleteLater()


def test_a_check_that_did_not_finish_is_not_said_to_be_a_refusal(qapp, sai):
    """The launcher's check that timed out (or broke) read "The launcher refuses: No answer within 120 s."."""
    from sandbox_ai_app import board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.check_running, page.check_token = True, 1
        page.checking_state = page.board.state()
        page.checked(1, None, TimeoutError("No answer within 120 s."), "local")
        text = page.verdict.text()
        assert "No answer within 120 s." in text and "refuses" not in text, text
        assert page.verdict.property("role") == "notice-warn"
    finally:
        page.deleteLater()


def test_what_a_project_file_cannot_hold_is_named_before_apply_leaves_it_out(env, qapp, sai, monkeypatch):
    """--auth-from-session, --rules FILE and options of Board.extra such as --name stay on the board and in its starts,
    but Apply leaves them out of the file (the launcher refuses a file with them): Apply's question names them."""
    board = B.from_argv(sai, "claude", ["--auth-from-session", "work", "--name", "mine", "--mode", "high",
                                        "--memory", "4g"])
    left = B.left_out_of_file(sai, board)
    assert left == ["--auth-from-session work", "--name mine"], left  # (--mode is the file's "mode": written)
    document, _ = B.project_document(sai, board)
    assert "--name" not in document["options"] and "--memory" in document["options"] and document["mode"] == "high"
    assert B.left_out_of_file(sai, B.from_argv(sai, "claude", ["--memory", "4g"])) == []

    from sandbox_ai_app import board_view as BV
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    folder = project(env, "p")
    monkeypatch.setattr(sai, "write_project", lambda directory, document: folder / ".sandbox-ai.json")
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.board = board
        board.add("workspace", path=str(folder))
        assert page.apply()
        asked = [text for _title, text, _ in widgets.SHOWN if "--auth-from-session work" in text]
        assert asked and "--name mine" in asked[0], widgets.SHOWN
    finally:
        page.deleteLater()


def test_a_dry_run_that_timed_out_on_this_machine_is_no_refusal(sai, monkeypatch):
    """The launcher's check of the board that ran out of time was a refusal ("sandbox-ai claude: no answer within
    60 s") and held Start back with it; it is a check that did not answer (as another host's ssh failing is)."""
    monkeypatch.setattr(sai, "call", lambda *a, **k: (124, "", "sandbox-ai claude --memory: no answer within 60 s"))
    with pytest.raises(TimeoutError) as caught:
        sai.host_dry_run("local", "claude", ["--memory", "4g"])
    assert "no answer within 60 s" in str(caught.value)
    monkeypatch.setattr(sai, "call", lambda *a, **k: (2, "", "sandbox-ai: error: --memory: bad"))
    plan, message = sai.host_dry_run("local", "claude", ["--memory", "4g"])
    assert plan is None and "bad" in str(message)


def test_the_dry_run_button_does_not_call_a_timeout_a_refusal(qapp, sai, monkeypatch):
    from sandbox_ai_app import board_view as BV
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.dry_run_done(None, TimeoutError("No answer within 120 s."))
        title, text, _ = widgets.SHOWN[-1]
        assert "refused" not in title and "No answer within 120 s." in text, widgets.SHOWN
    finally:
        page.deleteLater()


def test_the_launchers_findings_of_one_host_are_not_the_next_hosts(qapp, sai, monkeypatch):
    """Another host chosen: what the launcher of the host before refused about the board (its MCP servers, its tools, a
    key to keep, an image to build) stayed in the findings and as buttons until the new host's check came."""
    from sandbox_ai_app import board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.launcher_found = [B.Problem("error", "Unknown MCP server: radare2", None)]
        page.tools_found = [B.Problem("warning", "too many tools", None)]
        page.launcher_state = page.tools_state = page.board.state()
        page.secret_button.setVisible(True)
        page.build_button.setVisible(True)
        page.offered_keys, page.build_commands = ["KEY"], [["build", "claude"]]
        monkeypatch.setattr(page, "host", lambda: "lab")
        page.host_changed()
        assert page.launcher_found == [] and page.tools_found == [] and page.errors() == []
        assert not any("radare2" in page.findings.item(i).text() for i in range(page.findings.count()))
        assert page.secret_button.isHidden() and page.build_button.isHidden()
        assert page.offered_keys == [] and page.build_commands == []
    finally:
        page.deleteLater()


def test_agent_arguments_with_an_open_quote_are_an_error_not_dropped_in_silence(sai):
    """values() leaves arguments it cannot split out of the start: the start went without the task, with no finding."""
    board = B.from_argv(sai, "claude", [])
    board.first("agent").props["arguments"] = "fix 'it"
    errors = [p for p in B.problems(sai, board) if p.level == "error"]
    assert [p.node for p in errors] == [board.first("agent").id], errors
    assert "quotation" in errors[0].text
    board.first("agent").props["arguments"] = "fix 'it'"
    assert not [p for p in B.problems(sai, board) if p.level == "error"]


def test_the_buttons_of_an_older_verdict_go_when_the_board_changes(qapp, sai):
    """Keep the key, Reach past Tor and the ways out belong to the verdict of the board as it was: after an edit they
    did nothing when pressed (silently) until the next verdict came."""
    from sandbox_ai_app import board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        state = page.board.state()
        page.offered_keys, page.secret_state = ["KEY"], state
        page.bypass_target, page.bypass_state = "10.0.0.2:11434", state
        page.secret_button.setVisible(True)
        page.bypass_button.setVisible(True)
        page.show_ways([])
        page.ways, page.ways_state = [{"id": "x", "title": "t", "text": "t", "options": []}], state
        page.way_buttons[0].setVisible(True)
        page.refresh()
        assert not page.secret_button.isHidden() and not page.bypass_button.isHidden()  # (the same board: kept)
        page.board.add("limits")
        page.refresh()
        assert page.secret_button.isHidden() and page.bypass_button.isHidden() and page.way_buttons[0].isHidden()
    finally:
        page.deleteLater()


def test_a_team_check_answered_with_something_that_is_no_object_is_shown_not_raised(qapp, sai):
    from sandbox_ai_app import board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.team_running = True
        page.team_token = 1
        page.team_checked(1, page.board.state(), "local", ["not", "an object"], None)  # (a host's odd answer)
        assert page.team_verdict[3] is not None  # (said as "no answer", on the part: never an exception)
    finally:
        page.deleteLater()


def test_the_canvas_menu_offers_every_command_of_the_pages_buttons(qapp, sai):
    """Right-click (the app's rule: every button's command also in the menu): Open project folder…, New from preset…,
    Save, Change folder…, Apply…, Dry run and Clone were buttons only."""
    from PySide6.QtCore import QPointF
    from sandbox_ai_app import board_view as BV
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        menu = page.canvas_menu(QPointF(-5000, -5000))
        texts = [action.text() for action in menu.actions()]
        for button in (page.open_button, page.gallery_button, page.save_button, page.change_folder_button,
                       page.apply_button, page.dry_button):
            assert button.text() in texts, (button.text(), texts)
        clone = next(action for action in menu.actions() if action.text() == page.clone_button.text())
        assert [a.text() for a in clone.menu().actions()] == ["As a new project…", "As a new session"]
        page.apply_button.setEnabled(False)
        assert not next(a for a in page.canvas_menu(QPointF(-5000, -5000)).actions()
                        if a.text() == page.apply_button.text()).isEnabled()
    finally:
        page.deleteLater()


def test_an_optional_placeholder_left_empty_takes_only_its_argument_off_the_agent(sai):
    """The agent's arguments were one text: an optional placeholder left empty in one of them took every argument
    with it (--verbose too)."""
    board = B.from_argv(sai, "claude", [])
    board.first("agent").props["arguments"] = "--verbose 'look at <text:topic> now' --other"
    B.drop(board, ["<text:topic>"])
    assert board.first("agent").props["arguments"] == "--other"  # (an option before its value goes with it)
    board.first("agent").props["arguments"] = "'look at <text:topic> now' --verbose"
    B.drop(board, ["<text:topic>"])
    assert board.first("agent").props["arguments"] == "--verbose"
    board.first("agent").props["arguments"] = "--prompt <text:topic>"
    B.drop(board, ["<text:topic>"])
    assert board.first("agent").props["arguments"] == ""


def test_the_security_mode_of_the_project_file_counts_before_the_launcher_has_checked(sai):
    """security_mode() read only a --mode among Other options: a project file's own "mode": "high" gave no warning for
    a --decide ... =allow, and a toolchain's registry showed opened instead of refused, until the check answered."""
    board = B.from_project(sai, {"version": 1, "agent": "claude", "mode": "high", "options": ["--decide",
                                                                                              "pushes=allow"]}, "/tmp/p")
    assert B.security_mode(board) == "high"
    assert [p for p in B.problems(sai, board) if "pushes=allow" in p.text and p.level == "warning"]
    board.extra += ["--mode", "low"]  # (an option of the board wins over the file's key, as on a command line)
    assert B.security_mode(board) == "low"


def test_a_start_of_an_untrusted_board_here_asks_apply_and_goes_on(qapp, sai, monkeypatch, tmp_path):
    """User 2026-12-13: ".sandbox-ai.json ist nicht vertraut: ... wählen Sie dann Übernehmen ... <-- warum wird nicht
    nach Übernehmen gefragt sondern abgebrochen???" - Start on a board whose project file is not trusted opens the
    Apply question (the file and its changes, Write and trust) at once, and the start goes on after the yes; no
    'Not started' message."""
    from sandbox_ai_app import board_view as BV
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = BV.BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        folder = tmp_path / "proj"
        folder.mkdir()
        page.board = B.from_argv(sai, "claude", ["--workspace", str(folder)], [], workspaces=[str(folder)])
        page.directory = folder
        page.untrusted[page.key_of(folder)] = str(folder / ".sandbox-ai.json")
        asked = []
        monkeypatch.setattr(page, "apply", lambda then=None, lead="": asked.append((then, lead)) or True)
        assert page.start(session="s1") is False  # (waits for the Apply question)
        assert len(asked) == 1 and callable(asked[0][0]) and "not trusted" in asked[0][1]
        assert not [t for t, _, _ in widgets.SHOWN if t == i18n.tr("Not started")], widgets.SHOWN
    finally:
        page.deleteLater()
