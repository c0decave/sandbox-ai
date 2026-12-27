"""The start goes on after its preparation - or the human is told why not (user report 2026-11-27, app 0.2.11: the tab
Preparing the start ran `sandbox-ai toolchain add python@3.13` and android-sdk's build, ended with "prepared in 61 s;
der Start geht in einem eigenen Tab weiter" and exit status 0 - "aber leider ging er nicht weiter": no tab opened,
nothing said why).

What it was: the preparation's end (prerequisites.made) started nothing when the page's context had changed meanwhile
- and on the Board the context is a number of the board object, made anew by every edit (a part moved, a field typed,
an Undo: BoardPage.restore). Only app.log said "made, but the page shows another start now - not started". Now:

- the same start (its parts moved, an Undo and Redo: its options as they were) goes on;
- its options changed meanwhile: not started by itself, said - the page's notes and panel, a notification, the line
  above the tab that promised it - with Start it now;
- another board, project or host shown: said, naming the start to show again;
- something more missing after the tab: asked as the continuation ("Made for the start: …. One more is needed:");
- any other way the chain stops without its terminal and without a word: said after PROMISE_QUIET seconds;
- the start's terminal opened: the tab's line says where it went on, the log "made, started".

The Board here on lab (test_fix_plan_app's stand-in of its sandbox-ai) and on this machine; the end to end test runs
the tab's real command in a real terminal tab of the app (QtWebEngine, the fake xterm.js), its steps a fake
sandbox-ai."""
import json
import os
import re
import sys

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import applog, backend, prerequisites, terminal, widgets  # noqa: E402
from sandbox_ai_app.terminal_tools import TerminalBar  # noqa: E402
from test_fix_plan_app import ANDROID, fix, planned, ready  # noqa: E402,F401
from test_remote_chooser import driven, host, rows, select  # noqa: E402,F401
from test_remote_mcp_folder import added, answer, at_once, lab, on_lab  # noqa: E402,F401
from test_remote_paths import board, open_button, sai, shown_project, workspaces  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

PYTHON = fix("toolchain", "python@3.13", "the toolchain python@3.13 is not in the store",
             "add it from the signed catalog", [["sandbox-ai", "toolchain", "add", "python@3.13"]], duration="a download")
JDK = fix("toolchain", "jdk", "the toolchain jdk is not in the store", "add it from the signed catalog",
          [["sandbox-ai", "toolchain", "add", "jdk"]], duration="a download")
MADE = "Made for the start: sandbox-ai toolchain add python@3.13, sandbox-ai toolchain add android-sdk " \
       "--accept-android-sdk-license."


class Tab:
    """The terminal tab Preparing the start as the window hands it to ENDED (a StartTab): its line above (bar)."""

    def __init__(self):
        self.bar = TerminalBar()


def preparing(shown, planned, monkeypatch, plan=(PYTHON, ANDROID)):
    """Start pressed on SHOWN with PLAN missing there (the user's two fixes, the license accepted): the tab Preparing
    the start opened and recorded (shown.tabs), not ended yet. The log lines of the flow: shown.lines."""
    planned.plan = [dict(item) for item in plan]
    answer(planned, monkeypatch)
    monkeypatch.setattr(prerequisites, "accept_license", lambda *a, **k: True)
    shown.tabs, shown.lines = [], []
    shown.prerequisite_terminal = lambda: (lambda argv, title, ended: shown.tabs.append((argv, title, ended)) or True)
    real = applog.log
    monkeypatch.setattr(applog, "log", lambda level, where, text, *a, **k: (
        shown.lines.append(f"{level} {where}: {text}"), real(level, where, text, *a, **k)))
    notes = []
    real_notice = shown.prerequisite_notice
    monkeypatch.setattr(shown, "prerequisite_notice", lambda text, role="notice-warn", **kw: (
        notes.append((role, text, bool(kw.get("toast")))), real_notice(text, role, **kw)))
    shown.notes = notes
    assert shown.start() is False
    assert len(shown.tabs) == 1, (shown.tabs, widgets.SHOWN)
    return shown


def end_tab(shown, planned, status=0, made=True):
    """The tab ends with STATUS (what it made is there now: the plan has it no more); its view: a Tab."""
    argv, title, ended = shown.tabs[-1]
    if made:
        planned.plan = [item for item in planned.plan if item["kind"] not in ("toolchain",)] if status == 0 else \
            planned.plan
    view = Tab()
    ended.view = view
    ended(status)
    return view


def said_not_started(shown):
    return [text for role, text, toast in shown.notes if "Not started" in text]


def test_the_users_case_a_part_moved_meanwhile_the_start_goes_on(on_lab, planned, monkeypatch):
    """The user's case: 61 s of a tab, both steps done, exit 0 - and a board touched meanwhile (a part moved: one
    step of Undo, which makes the board anew). It was "made, but the page shows another start now - not started",
    in the log only. The same start goes on, and the tab's line says where."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    node = shown.board.first("agent")
    before = shown.prerequisite_context()
    shown.change("Move", lambda: setattr(shown.board.node(node.id), "x", node.x + 40))
    assert shown.prerequisite_context() != before, "the board was made anew (as Undo's every step does)"
    view = end_tab(shown, planned)
    assert len(shown.started) == 1, (shown.lines, widgets.SHOWN)
    assert said_not_started(shown) == []
    assert view.bar.text().startswith("The start went on in a tab of its own: "), view.bar.text()
    assert any("made, started" in line for line in shown.lines), shown.lines
    assert not any("not started" in line for line in shown.lines if "prerequisites" in line), shown.lines


def test_its_options_changed_meanwhile_it_is_said_with_start_it_now(on_lab, planned, monkeypatch):
    """The board's start was edited while it was prepared (an option added): starting it by itself would start what
    was not asked for. Said where the human looks - the page's notes (a notification), its panel, the tab's line -
    with Start it now, which starts the board as it is now."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    shown.take_start("claude", [*shown.prerequisite_argv(), "--cpus", "2"])
    view = end_tab(shown, planned)
    assert shown.started == []
    (text,) = said_not_started(shown)
    assert text == MADE + " Not started: its options were changed meanwhile, so it does not start by itself.", text
    assert any(toast for role, said, toast in shown.notes if said == text), "a notification too"
    assert view.bar.text() == text and view.bar.choices() == ["Start it now", "Close"]
    panel = shown.preparing_panel
    assert not panel.isHidden() and text in [label.text() for label in panel.labels]
    assert [button.text() for button in panel.buttons] == ["Start it now"]
    assert any("made, not started: its options were changed meanwhile" in line for line in shown.lines)
    assert view.bar.choose("Start it now")
    assert len(shown.started) == 1, (shown.lines, widgets.SHOWN)


def test_another_board_shown_meanwhile_names_the_start_to_show_again(on_lab, planned, monkeypatch):
    """Another board on the page when the tab ends (a preset loaded, another project's tab): it is not the start that
    was asked for, and the one asked for is not shown - said, naming it; nothing starts."""
    from sandbox_ai_app import board as B
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    folder = on_lab.project
    shown.set_board(B.from_argv(planned, "codex", ["--workspace", folder], []), None)
    view = end_tab(shown, planned)
    assert shown.started == []
    (text,) = said_not_started(shown)
    assert text == MADE + " Not started: the page shows another start now. Show this one again and press Start: " \
        "the board of " + folder + " on lab.", text
    assert view.bar.text() == text and view.bar.choices() == []


def test_one_more_need_after_the_tab_is_asked_as_its_continuation(on_lab, planned, monkeypatch):
    """What is missing only once the first was made (the plan names jdk now): asked at once, the question saying what
    was made and that one more is needed - not a silent stop."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    planned.asked.clear()
    argv, title, ended = shown.tabs[-1]
    planned.plan = [dict(JDK)]
    ended(0)
    question = [text for asked_title, text, _ in planned.asked if asked_title == "What the start lacks"]
    assert question and question[0].startswith(MADE[:-1] + ". One more is needed:\n\nThis start needs what is not "
                                                            "there yet on lab:\n\n1. the toolchain jdk is not in "
                                                            "the store"), question
    assert len(shown.tabs) == 2, "jdk added in a tab of its own; the start goes on at its end"
    end_tab(shown, planned)
    assert len(shown.started) == 1


def test_still_missing_after_its_fix_ran_is_said_in_the_tabs_line_too(on_lab, planned, monkeypatch):
    """The plan still names what the tab made (a store that does not take it): the message says what was made and
    what is still missing, and the line above the tab says it too, once nothing else is under way."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    widgets.SHOWN.clear()
    view = end_tab(shown, planned, made=False)
    assert shown.started == []
    (said,) = [text for title, text, _ in widgets.SHOWN if title == "Not started"]
    assert said.startswith(MADE[:-1] + ". One more is needed:\n\n") and "still so after its fix ran" in said, said
    assert view.bar.text() == "", "not before the page is quiet"
    quiet(shown, monkeypatch)
    assert view.bar.text().startswith("Not started: Made for the start: "), view.bar.text()
    assert "still so after its fix ran" in view.bar.text()


def quiet(shown, monkeypatch, seconds=None):
    """The promise looked at as PROMISE_QUIET seconds later, twice (the first look notes the quiet)."""
    now = prerequisites.time.monotonic()
    shown.promise_tick()
    later = now + (seconds if seconds is not None else prerequisites.PROMISE_QUIET + 1)
    monkeypatch.setattr(prerequisites.time, "monotonic", lambda: later)
    shown.promise_tick()


def test_a_chain_that_stops_without_a_word_is_said_after_the_quiet_time(on_lab, planned, monkeypatch):
    """Whatever stops the start between the tab's end and its terminal without saying so (a fault of the app) is not
    silent any more: once nothing is under way for it, the human is told, with Start it now."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    real_start = shown.start
    monkeypatch.setattr(shown, "start", lambda *a, **k: False)  # (a start that returns and does nothing)
    view = end_tab(shown, planned)
    assert shown.started == [] and said_not_started(shown) == []
    quiet(shown, monkeypatch)
    (text,) = said_not_started(shown)
    assert "it stopped before its terminal opened, and nothing said why" in text and text.startswith(MADE)
    assert view.bar.choices() == ["Start it now", "Close"]
    monkeypatch.setattr(shown, "start", real_start)
    assert view.bar.choose("Start it now")
    assert len(shown.started) == 1


def test_what_is_still_under_way_is_waited_for_then_said(on_lab, planned, monkeypatch):
    """A question open, a check running: the start waits (not said as stopped); under way longer than PROMISE_WAIT, it
    is said with what it waits for."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    monkeypatch.setattr(shown, "start", lambda *a, **k: False)
    end_tab(shown, planned)
    monkeypatch.setattr(widgets, "QUESTIONS_OPEN", 1)
    quiet(shown, monkeypatch)
    assert said_not_started(shown) == [], "a question is open: the start waits for its answer"
    quiet(shown, monkeypatch, seconds=prerequisites.PROMISE_WAIT + 1)
    (text,) = said_not_started(shown)
    assert "it still waits after 15 minutes: a question is open" in text


def test_a_second_start_pressed_meanwhile_starts_it_once(on_lab, planned, monkeypatch):
    """Start pressed again while the tab runs: it waits for this preparation ("still preparing") and the start goes on
    once, at the tab's end."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    assert shown.start() is False and len(shown.tabs) == 1
    assert any("Preparing (1 of 2)" in text or "Still" in text for role, text, toast in shown.notes), shown.notes
    end_tab(shown, planned)
    assert len(shown.started) == 1, shown.started


def test_the_tab_closed_before_its_end_says_what_was_not_made(on_lab, planned, monkeypatch):
    """The tab closed while it ran (its command ended by the close): not everything was made - said, nothing starts,
    nothing promised (the tab's line never said that the start goes on)."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    end_tab(shown, planned, status=-1, made=False)
    assert shown.started == []
    assert ("notice-error", "Not everything could be made for the start.", True) in shown.notes
    assert not shown.__dict__.get("start_promises")


def test_the_tab_closed_after_its_end_is_no_error(on_lab, planned, monkeypatch):
    """Closed by the human after its end, before the outcome is written above it: the page and the notification say
    it; the gone tab is not written to."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    shown.take_start("claude", [*shown.prerequisite_argv(), "--cpus", "2"])
    argv, title, ended = shown.tabs[-1]
    view = Tab()
    view.bar.deleteLater()
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    ended.view = view
    planned.plan = []
    ended(0)
    assert len(said_not_started(shown)) == 1


def test_two_preparations_at_once_each_ends_for_its_own_board(on_lab, planned, monkeypatch):
    """A's tab runs, the board of another start shown and started (B's tab): A's end says that A is not shown; B's end
    starts B."""
    from sandbox_ai_app import board as B
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    first_ended = shown.tabs[-1][2]
    board_b = B.from_argv(planned, "claude", ["--mcp", "playwright", "--toolchain", "go", "--workspace",
                                              on_lab.project], [])
    shown.set_board(board_b, None)
    shown.remote_project = ("lab", on_lab.project)
    shown.check()
    planned.plan = [dict(fix("toolchain", "go", "the toolchain go is not in the store", "add it",
                             [["sandbox-ai", "toolchain", "add", "go"]]))]
    assert shown.start() is False and len(shown.tabs) == 2
    first_ended.view = Tab()
    first_ended(0)
    assert shown.started == []
    (text,) = said_not_started(shown)
    assert "the page shows another start now" in text
    end_tab(shown, planned)
    assert len(shown.started) == 1


def test_the_tabs_last_line_says_what_happens_if_it_cannot(on_lab, planned, monkeypatch):
    """The tab's last line does not promise what the app may not do: the start goes on, else the line above says why."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    end = next(word for word in shown.tabs[-1][0] if word.startswith("--end="))
    assert end == "--end=the start goes on in a tab of its own; if it cannot, the line above says why", end


# -- this machine: the Board's own start, and the end to end run in a real terminal tab --

@pytest.fixture
def here(qapp, sai, tmp_path, monkeypatch):
    """The Board of this machine with a workspace and the user's toolchains; its sandbox-ai answered by a stand-in:
    the plan (here.plan) less what the tab's fake sandbox-ai did (written to here.done); what starts: here.started."""
    from sandbox_ai_app import board as B
    from sandbox_ai_app.board_view import BoardPage
    monkeypatch.setenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", "1")
    workspace = tmp_path / "project"
    workspace.mkdir()
    done = tmp_path / "done.txt"
    done.write_text("")
    page = BoardPage(sai, lambda argv, title, **kw: page.started.append((argv, title)), lambda: {"board_grid": 20})
    page.started, page.plan, page.done = [], [dict(PYTHON), dict(ANDROID)], done

    def left():
        made = done.read_text().splitlines()
        return [item for item in page.plan if " ".join(item["commands"][0][1:]) not in made]

    def run(name, *args, **kw):
        if args and args[-1] == "--fix-plan":
            return 0, json.dumps({"fixes": left(), "questions": "all", "mode": "medium"}), ""
        return 0, "done", ""
    monkeypatch.setattr(sai, "host_run", run)
    monkeypatch.setattr(sai, "fix_questions", lambda: "all")
    monkeypatch.setattr(prerequisites, "background", at_once)
    monkeypatch.setattr(prerequisites, "accept_license", lambda *a, **k: True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    widgets.SHOWN.clear()
    script = tmp_path / "sandbox-ai"
    script.write_text(f"#!/bin/sh\necho \"agent-sandbox: $* (fake)\"\necho \"$*\" >> {done}\n")
    script.chmod(0o755)
    monkeypatch.setattr(sai, "command", lambda *args: [str(script), *args])

    def accepted():
        page.checking_state = page.board.state()
        page.check_token += 1
        page.checked(page.check_token, ({"agent": "claude"}, ""), None, "local")
    page.check = accepted
    page.set_board(B.from_argv(sai, "claude", ["--toolchain", "python@3.13", "--toolchain", "android-sdk",
                                                "--workspace", str(workspace)], []), None)
    page.check()
    yield page
    page.close()
    page.deleteLater()


def test_on_this_machine_a_part_moved_meanwhile_the_start_goes_on(here, monkeypatch):
    here.tabs = []
    here.prerequisite_terminal = lambda: (lambda argv, title, ended: here.tabs.append((argv, title, ended)) or True)
    assert here.start() is False and len(here.tabs) == 1, widgets.SHOWN
    node = here.board.first("agent")
    here.change("Move", lambda: setattr(here.board.node(node.id), "y", node.y + 40))
    here.done.write_text("toolchain add python@3.13\ntoolchain add android-sdk --accept-android-sdk-license\n")
    view = Tab()
    here.tabs[0][2].view = view
    here.tabs[0][2](0)
    assert len(here.started) == 1, widgets.SHOWN
    assert view.bar.text().startswith("The start went on in a tab of its own: claude")


def test_end_to_end_the_tab_runs_its_steps_and_the_start_opens_its_tab(here, qapp, tmp_path, wait, monkeypatch):
    """The app's flow as the user had it: Start on the Board, the one question answered, the tab Preparing the start
    a real terminal tab of the app (its command the app's own CHAIN, its steps a fake sandbox-ai), a part moved while
    it runs; at its end the start goes on - its terminal is asked for - and the line above the preparation's tab says
    where it went on."""
    import shutil
    import types
    from pathlib import Path
    from sandbox_ai_app import terminal as T, ui
    if T.MISSING:
        pytest.skip(f"QtWebEngine is not installed: {T.MISSING}")
    monkeypatch.setattr(T, "available", lambda web=None: (True, ""))
    tests = Path(__file__).resolve().parent
    web = tmp_path / "web"
    (web / "vendor").mkdir(parents=True)
    for name in ("terminal.html", "terminal.js"):
        shutil.copy(tests.parent / "sandbox_ai_app" / "web" / name, web / name)
    for name in ("xterm.js", "addon-fit.js", "xterm.css"):
        shutil.copy(tests / "fake_xterm" / name, web / "vendor" / name)
    terminals = T.TerminalsPage(web)
    window = types.SimpleNamespace(sai=types.SimpleNamespace(settings=lambda: {"terminal": "app"}),
                                   terminals=terminals, show_page=lambda key: None, own_starts=[], project=None)
    views = []
    original = terminals.make_tab
    monkeypatch.setattr(terminals, "make_tab", lambda *a, **k: views.append(original(*a, **k)) or views[-1])
    here.prerequisite_terminal = lambda: (lambda argv, title, ended: ui.MainWindow.in_terminal(
        window, argv, title, embedded=True, ended=ended))
    assert here.start() is False
    assert wait(lambda: views, 30), "the tab Preparing the start never came"
    node = here.board.first("agent")
    here.change("Move", lambda: setattr(here.board.node(node.id), "x", node.x + 60))
    assert wait(lambda: here.started, 60), (here.done.read_text(), widgets.SHOWN)
    assert here.done.read_text().splitlines() == ["toolchain add python@3.13",
                                                  "toolchain add android-sdk --accept-android-sdk-license"]
    (argv, title), = here.started
    assert title == "claude"
    assert views[0].bar.text().startswith("The start went on in a tab of its own: claude"), views[0].bar.text()
    terminals.deleteLater()


# -- a page of its own (the Start page's mixin): another host chosen meanwhile --

def test_a_page_that_shows_another_host_now_says_it(qapp, tmp_path, monkeypatch):
    from test_prepare_progress import FakeSai, Page
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(terminal, "available", lambda web=None: (True, ""))
    monkeypatch.setattr(prerequisites, "background", at_once)
    page = Page(FakeSai(tmp_path / "sandbox-ai"))
    started, where = [], ["local"]
    page.host = lambda: where[0]
    page.provide({"--mcp": ["fetch"]}, [], "local", ("local", "{}"), lambda: started.append(True), "start",
                 context="local", agent="claude")
    where[0] = "lab"
    view = Tab()
    ended = page.tabs[0][3]
    ended.view = view
    ended(0)
    assert started == []
    said = [text for role, text in page.notes if "Not started" in text]
    assert said == ["Made for the start: MCP server fetch. Not started: the page shows another start now. Show this "
                    "one again and press Start: the start on this computer."], page.notes
    assert view.bar.text() == said[0]
    page.deleteLater()


# -- a preset's preparation: one click prepares AND starts (user 2026-12-21: "nichts startet von selbst" after 49 s) --

def preset_preparing(board, lab, host, monkeypatch, wait):
    """A preset with binwalk loaded on lab's folder: its MCP server added in the tab Preparing the start, whose last
    line says the start goes on (in a tab of its own) - by itself, once it is made."""
    from test_remote_mcp_folder import binwalk_preset
    shown_project(lab, monkeypatch, error="no such file")
    driven(monkeypatch, wait, lambda dialog: select(dialog, "proj/") and dialog.chosen())
    open_button(board).click()
    assert wait(lambda: board.remote_project == ("lab", str(host / "proj")), 20)
    board.tabs, board.started = [], []
    board.prerequisite_terminal = lambda: (lambda argv, title, ended: board.tabs.append((argv, title, ended)) or True)
    board.terminal = lambda argv, title, **kw: board.started.append((argv, title))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "workspace")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    board.new_from_preset(binwalk_preset(lab))
    (argv, title, ended), = board.tabs
    end = next(word for word in argv if word.startswith("--end="))
    assert "Start starts it" not in end and "the start goes on in a tab of its own" in end, end
    lab.lab_servers.append("binwalk")  # (what the tab adds is there at its end)

    def accepted():
        board.checking_state = board.board.state()
        board.check_token += 1
        board.checked(board.check_token, ({"agent": "claude"}, ""), None, "lab")
    board.check = accepted
    board.check()
    return ended


def test_a_preset_prepared_and_start_pressed_meanwhile_goes_on_once(board, lab, host, monkeypatch, wait):
    ended = preset_preparing(board, lab, host, monkeypatch, wait)
    assert board.start() is False, "it waits for the preset's preparation"
    view = Tab()
    ended.view = view
    ended(0)
    assert len(board.started) == 1, widgets.SHOWN
    assert view.bar.text().startswith("The start went on in a tab of its own: "), view.bar.text()


def test_a_preset_prepared_starts_by_itself_one_click_prepares_and_starts(board, lab, host, monkeypatch, wait):
    """The user's case: the "every MCP server" preset, its servers added in the tab - and then nothing. Now its start
    goes on by itself once the tab ended well (the page's Start as it is set), once, and the tab's line says where."""
    ended = preset_preparing(board, lab, host, monkeypatch, wait)
    view = Tab()
    ended.view = view
    ended(0)
    # (the page's Start as set: as a session - whether one of that name runs there is looked up first)
    assert wait(lambda: len(board.started) == 1, 20), widgets.SHOWN
    assert view.bar.text().startswith("The start went on in a tab of its own: "), view.bar.text()
    assert len(board.started) == 1


def test_a_preset_whose_preparation_failed_does_not_start_and_offers_try_again(board, lab, host, monkeypatch,
                                                                                wait):
    """A step that failed (the tab closed early, a pull that broke off): nothing starts; what failed is said, with
    Try again on the page's panel - which makes it again and then starts."""
    ended = preset_preparing(board, lab, host, monkeypatch, wait)
    lab.lab_servers.remove("binwalk")  # (not made)
    view = Tab()
    ended.view = view
    ended(1)
    assert board.started == []
    panel = board.preparing_panel
    assert not panel.isHidden() and [button.text() for button in panel.buttons] == ["Try again"]
    assert any("binwalk" in label.text() for label in panel.labels)
    board.tabs.clear()
    panel.buttons[0].click()
    assert wait(lambda: len(board.tabs) == 1, 20), "made again in a tab of its own"
    lab.lab_servers.append("binwalk")
    board.tabs[0][2](0)
    assert wait(lambda: len(board.started) == 1, 20), widgets.SHOWN


def test_try_again_after_the_board_was_changed_runs_the_current_boards_start(board, lab, host, monkeypatch, wait):
    """Try again on the panel of a failed preparation, the board changed meanwhile (an option added): it prepares and
    starts the board as it is NOW - not the stale continuation of the board that failed, which said "its options
    were changed meanwhile" and started nothing (review of fix/086-start)."""
    ended = preset_preparing(board, lab, host, monkeypatch, wait)
    lab.lab_servers.remove("binwalk")  # (not made)
    view = Tab()
    ended.view = view
    ended(1)
    assert board.started == []
    panel = board.preparing_panel
    board.take_start("claude", [*board.prerequisite_argv(), "--cpus", "2"])
    board.tabs.clear()
    panel.buttons[0].click()
    assert wait(lambda: len(board.tabs) == 1, 20), "made again in a tab of its own, for the board as it is now"
    lab.lab_servers.append("binwalk")
    board.tabs[0][2](0)
    assert wait(lambda: len(board.started) == 1, 20), widgets.SHOWN
    line = " ".join(str(token) for token in board.started[0][0])  # (lab's: one ssh line)
    assert re.search(r"--cpus[ =]'?2\b", line), line


def test_a_preset_prepared_start_pressed_then_its_options_changed_is_said(board, lab, host, monkeypatch, wait):
    ended = preset_preparing(board, lab, host, monkeypatch, wait)
    assert board.start() is False
    board.take_start("claude", [*board.prerequisite_argv(), "--cpus", "2"])
    view = Tab()
    ended.view = view
    ended(0)
    assert board.started == []
    assert view.bar.text().endswith("Not started: its options were changed meanwhile, so it does not start by "
                                    "itself."), view.bar.text()
    assert view.bar.choose("Start it now")
    assert len(board.started) == 1, widgets.SHOWN


# -- another board by its context alone (as test_guide_view's stories show one): never taken as this start --

def test_a_context_of_another_board_is_another_start_even_with_the_same_board_object(on_lab, planned, monkeypatch):
    """Lead, 2026-11-27 (test_guide_view): the page's context says another board (its number is one no edit of this
    page made), while the board object and its options look the same. That is another start: the preparation's end
    starts nothing and says so, with no Start it now (it would start the board shown, not the one prepared)."""
    shown = preparing(ready(on_lab, planned), planned, monkeypatch)
    host, serial, folder = shown.prerequisite_context()
    monkeypatch.setattr(shown, "prerequisite_context", lambda: (host, serial + 1000, folder))
    view = end_tab(shown, planned)
    assert shown.started == []
    (text,) = said_not_started(shown)
    assert "the page shows another start now" in text and view.bar.choices() == []


def test_a_read_answered_for_another_boards_context_makes_nothing(on_lab, planned, monkeypatch):
    """The read of what the start needs answers once the page's context is another board's: nothing is asked, made or
    started (the rule of test_guide_view's "a build for another board starts nothing")."""
    shown = ready(on_lab, planned)
    planned.plan = [dict(PYTHON)]
    answer(planned, monkeypatch)
    host, serial, folder = shown.prerequisite_context()
    contexts = iter([(host, serial, folder)])
    monkeypatch.setattr(shown, "prerequisite_context", lambda: next(contexts, (host, serial + 1000, folder)))
    planned.asked.clear()
    planned.ran.clear()
    started = []
    assert shown.check_prerequisites(then=lambda: started.append(1)) is True
    made = [args for args in planned.ran if args[1:2] in (("toolchain",), ("build",), ("mcp",), ("identities",))]
    assert started == [] and planned.asked == [] and made == []


# -- Create on a preset starts whether or not something had to be prepared (review 2026-12-21, R2-3) --

def preset_on_lab(board, lab, host, monkeypatch, wait):
    """The Board on lab's folder, ready for New from preset…: its starts recorded (board.started, the tabs Preparing
    the start in board.tabs), the launcher's check accepting every board."""
    shown_project(lab, monkeypatch, error="no such file")
    driven(monkeypatch, wait, lambda dialog: select(dialog, "proj/") and dialog.chosen())
    open_button(board).click()
    assert wait(lambda: board.remote_project == ("lab", str(host / "proj")), 20)
    board.tabs, board.started = [], []
    board.prerequisite_terminal = lambda: (lambda argv, title, ended: board.tabs.append((argv, title, ended)) or True)
    board.terminal = lambda argv, title, **kw: board.started.append((argv, title))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "workspace")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)

    def accepted():
        board.checking_state = board.board.state()
        board.check_token += 1
        board.checked(board.check_token, ({"agent": "claude"}, ""), None, "lab")
    board.check = accepted
    return board


def test_a_preset_whose_needs_are_all_there_starts_at_once(board, lab, host, monkeypatch, wait):
    """binwalk is on lab already: nothing is prepared - and Create starts it all the same (it started only when
    something had to be made first)."""
    from test_remote_mcp_folder import binwalk_preset
    preset_on_lab(board, lab, host, monkeypatch, wait)
    lab.lab_servers.append("binwalk")
    board.new_from_preset(binwalk_preset(lab))
    assert board.tabs == [], "nothing to prepare"
    assert wait(lambda: len(board.started) == 1, 20), widgets.SHOWN
    assert len(board.started) == 1


def test_a_preset_that_needs_nothing_starts_at_once(board, lab, host, monkeypatch, wait):
    from sandbox_ai_app import presets
    preset_on_lab(board, lab, host, monkeypatch, wait)
    plain = presets.from_document(lab, {"format": presets.FORMAT, "version": 1, "id": "plain", "title": "Plain",
                                        "agent": "claude", "options": []})
    board.new_from_preset(plain)
    assert wait(lambda: len(board.started) == 1, 20), widgets.SHOWN


def test_a_preset_with_a_declined_part_says_it_is_not_started_with_start_anyway(board, lab, host, monkeypatch,
                                                                                  wait):
    """Its MCP server declined in the question: nothing starts by itself (it would lack it), and the panel says so -
    what is not made with its button, and Start anyway, which goes on into the page's Start (asked again there)."""
    from test_remote_mcp_folder import binwalk_preset
    preset_on_lab(board, lab, host, monkeypatch, wait)
    asked = []
    monkeypatch.setattr(board, "ask_fix_plan", lambda host_, rows, questions: asked.append(rows) or set())
    board.new_from_preset(binwalk_preset(lab))
    assert len(asked) == 1 and board.started == [] and board.tabs == []
    panel = board.preparing_panel
    assert not panel.isHidden()
    assert panel.line.text().startswith("Not started"), panel.line.text()
    assert any("binwalk" in label.text() for label in panel.labels)
    names = [button.text() for button in panel.buttons]
    assert "Add MCP server" in names and "Start anyway" in names, names
    next(button for button in panel.buttons if button.text() == "Start anyway").click()
    assert len(asked) == 2, "Start anyway goes on into the Start, which asks about what is missing"


def test_a_preset_picked_in_the_start_pages_chooser_prepares_but_starts_nothing(board, lab, host, monkeypatch,
                                                                                wait):
    """A preset picked in the Start page's chooser fills in the start (start=False): what it needs is made, its start
    is the page's Start - the tab's last line says so."""
    from test_remote_mcp_folder import binwalk_preset
    preset_on_lab(board, lab, host, monkeypatch, wait)
    board.new_from_preset(binwalk_preset(lab), start=False)
    (argv, title, ended), = board.tabs
    end = next(word for word in argv if word.startswith("--end="))
    assert "Start starts it" in end, end
    lab.lab_servers.append("binwalk")
    ended(0)
    assert board.started == []


# -- a quick step that fails stops nothing else (review 2026-12-21, R2-4) --

def test_a_failed_quick_step_still_runs_the_tab_and_nothing_stays_waiting(board, lab, host, monkeypatch, wait):
    """The preset needs the identity x (made at once, in the background) and binwalk (added in the tab). `identities
    add x` fails on lab: binwalk is added all the same - the tab opens -, the start does not go on (x is missing),
    and at the end every item is done, failed or not tried: none stays "waiting"."""
    from sandbox_ai_app import presets
    preset_on_lab(board, lab, host, monkeypatch, wait)
    monkeypatch.setattr(lab, "host_identities", lambda name: [], raising=False)
    both = presets.from_document(lab, {"format": presets.FORMAT, "version": 1, "id": "both", "title": "Both",
                                       "agent": "claude", "options": ["--identity", "x", "--mcp", "binwalk"]})
    board.new_from_preset(both)
    assert any(args[1:3] == ("identities", "add") for args in lab.ran), lab.ran
    assert len(board.tabs) == 1, "the MCP server is added although the identity failed"
    argv, title, ended = board.tabs[0]
    end = next(word for word in argv if word.startswith("--end="))
    assert "the start goes on" not in end, end
    lab.lab_servers.append("binwalk")
    ended(0)
    assert board.started == []
    states = [item.state for item in board.last_preparation.items]
    assert "waiting" not in states and "failed" in states and "done" in states, states
    panel = board.preparing_panel
    assert not panel.isHidden() and any("identity x" in label.text() for label in panel.labels)
    assert not any(label.text().endswith(": waiting") for label in panel.labels)
