"""A terminal tab says when its agent waits for the human (user 2026-11-30: "when claude or codex in Terminals asks a
question, the tab should show it"): the bell (BEL outside every string - an OSC string ends with BEL too, which is no
bell) or an OSC 9 / OSC 777 notification in the output, or - for an agent without a bell - its well-known question on
the screen. The tab is marked (" (?)", the warning colour, a tooltip line) only while the human does not see it, and
the mark goes when they show the tab, type in it or its command ends; the saved titles never hold it."""
import json

import pytest

from sandbox_ai_app import pty_bridge, state, terminal_text, theme

# -- the scan of the output (no Qt) --


def count(*chunks):
    scan = pty_bridge.AttentionScan()
    return [scan.feed(chunk) for chunk in chunks]


@pytest.mark.parametrize("chunks, expected", [
    ([b"plain output\r\n"], [0]),
    ([b"done\x07"], [1]),
    ([b"\x07\x07"], [2]),
    ([b"\x1b]0;a title\x07"], [0]),                              # the BEL ends the OSC string: no bell
    ([b"\x1b]0;a title\x1b\\"], [0]),
    ([b"\x1b]0;a ti", b"tle\x07 text"], [0, 0]),                  # cut by the end of a read
    ([b"\x1b]0;a title", b"\x07\x07"], [0, 1]),                  # the first BEL ends the string, the second rings
    ([b"\x1b", b"]0;t\x07"], [0, 0]),                            # cut inside the introducer
    ([b"\x1b]52;c;" + b"QUJD" * 5000, b"\x07"], [0, 0]),         # a long OSC 52, cut
    ([b"\x1bPtmux;x\x07y", b"\x1b\\"], [0, 0]),                  # a DCS string ends with ST only
    ([b"\x1b]9;Claude needs your input\x07"], [1]),              # OSC 9: a notification
    ([b"\x1b]9;4;3;40\x07\x1b]9;4;0\x1b\\"], [0]),               # OSC 9;4: the progress bar (Claude Code)
    ([b"\x1b]9;9;/work\x07"], [0]),                              # ConEmu's cwd
    ([b"\x1b]777;notify;Codex;approval needed\x1b\\"], [1]),     # OSC 777
    ([b"\x1b]777;other;x\x07"], [0]),
    ([b"\x1b[31mred\x1b[m \x07"], [1]),
    ([b""], [0]),
])
def test_the_scan_counts_bells_and_notifications_not_the_ends_of_strings(chunks, expected):
    assert count(*chunks) == expected


def test_a_bell_after_an_unfinished_string_of_another_read_is_kept_apart():
    scan = pty_bridge.AttentionScan()
    assert scan.feed(b"\x1b]0;title\x07\x07\x1b]0;x") == 1 and scan.feed(b"\x07") == 0 and scan.feed(b"\x07") == 1


def test_a_string_that_never_ends_does_not_grow_the_scan_without_bound():
    scan = pty_bridge.AttentionScan()
    scan.feed(b"\x1b]52;c;")
    for _ in range(100):
        scan.feed(b"A" * 65536)
    assert len(scan.carry) <= pty_bridge.STRING_CARRY


@pytest.mark.parametrize("data, typing", [
    (b"a", True), (b"\r", True), (b"\x1b[A", True), (b"\x1b", True), (b"\x03", True),
    (b"\x1b[I", False), (b"\x1b[O", False),                       # focus reports
    (b"\x1b[12;40R", False), (b"\x1b[?62;4c", False), (b"\x1b[0n", False), (b"\x1b[?2026;2$y", False),
    (b"\x1b]11;rgb:1e1e/1e1e/1e1e\x1b\\", False),
    (b"\x1b[I\x1b[12;40R", False), (b"\x1b[Ix", True),
    # review 2026-12-02 r3-6: xterm.js answers more queries by itself - none of them is typing (the "(?)" waiting mark
    # was cleared by them): secondary and tertiary attributes, kitty keyboard flags, size reports, colour scheme, version
    (b"\x1b[>0;276;0c", False), (b"\x1b[=0c", False), (b"\x1b[?0u", False), (b"\x1b[?31u", False),
    (b"\x1b[8;24;80t", False), (b"\x1b[4;600;800t", False), (b"\x1b[9;50;200t", False),
    (b"\x1b[?997;1n", False), (b"\x1bP>|xterm.js(5.5.0)\x1b\\", False), (b"\x1b[>0;276;0c\x1b[?0u\x1b[8;24;80t", False),
    (b"\x1b[>0;276;0cx", True), (b"\x1b[97u", True), (b"\x1b[1;5C", True), (b"\x1b[3~", True),
])
def test_what_the_terminal_answers_by_itself_is_no_typing(data, typing):
    assert pty_bridge.is_typing(data) is typing


# -- the screen --

CLAUDE = """ ╭──────────────────────────────────────────╮
 │ Bash command                             │
 │   git push origin main                   │
 ╰──────────────────────────────────────────╯
 Do you want to proceed?
 ❯ 1. Yes
   2. Yes, and don't ask again for git push commands in /work
   3. No, and tell Claude what to do differently (esc)
"""
CLAUDE_QUESTION = """ Which database should the app use?

 ❯ 1. SQLite
   2. Postgres
   3. Type something else

 Enter to select · ↑/↓ to navigate · Esc to cancel
"""
CODEX = """  Would you like to run the following command?

  $ git push origin main

› 1. Yes, proceed (y)
  2. Yes, and don't ask again for commands that start with `git push` (p)
  3. No, and tell Codex what to do differently (esc)

  Press enter to confirm or esc to cancel
"""
OPENCODE = """  Permission required
  Run `git push`
  Allow once   Allow always   Reject
"""


@pytest.mark.parametrize("text", [CLAUDE, CLAUDE_QUESTION, CODEX, OPENCODE, "Overwrite the file? [y/N] ",
                                  "\n".join(["line"] * 40) + "\n" + CLAUDE + "\n\n\n"])
def test_the_screens_of_an_agent_that_asks_are_recognised(text):
    assert terminal_text.screen_asks(text)


@pytest.mark.parametrize("text", [
    "", "$ ls\nREADME.md  src\n$ ", "Compiling...\nDo you want to proceed?\n",       # the question alone: no answers
    "The agent said: Do you want to proceed? and then moved on.\nDone.\n",
    "1. Yes\n2. No\n",                                                            # a list without the question
    "Tests: 3 passed, 0 failed [y/N] is how the prompt reads\nall done\n",       # [y/N] not at the end
    "Press Enter to select a file\nEsc closes the window\n",
    "Would you like to run the tests? I can do that.\nThey take a minute.\n",
    CLAUDE + "\n".join(["new output"] * 40),                                       # the question scrolled away
])
def test_normal_output_is_no_question(text):
    assert not terminal_text.screen_asks(text)


# -- the tab --

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from conftest import open_tab  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from sandbox_ai_app import widgets  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401


@pytest.fixture
def page(terminal, stub_web, sai, monkeypatch):
    monkeypatch.setattr(widgets, "SHOWN", [])
    found = terminal.TerminalsPage(stub_web, sai=sai)
    found.watching = True  # the human has the window (offscreen windows are never the active one)
    monkeypatch.setattr(found, "window_active", lambda: found.watching)
    found.show()
    yield found
    found.close_all()
    found.deleteLater()


def two_tabs(page, sai):
    first = open_tab(page, sai.command("attach", "web"), "web")
    second = open_tab(page, sai.command("attach", "api"), "api")
    page.tabs.setCurrentWidget(second)
    return first, second  # (the second is the current one)


def tab(page, view):
    index = page.tabs.indexOf(view)
    return page.tabs.tabText(index), page.tabs.tabToolTip(index), page.tabs.tabBar().tabTextColor(index)


def test_a_bell_in_a_tab_the_human_does_not_see_marks_it(page, sai):
    web, api = two_tabs(page, sai)
    before = tab(page, web)
    web.attention.emit("bell")
    text, tip, color = tab(page, web)
    assert text == "web (?)" and tip.endswith("\nThe terminal is waiting for you") and tip.startswith(before[1])
    assert color == QColor(theme.color("warn")) and web.asks
    assert tab(page, api)[0] == "api", "the other tab is not touched"
    # Ringing again changes nothing (no second mark).
    web.attention.emit("bell")
    assert page.tabs.tabText(page.tabs.indexOf(web)) == "web (?)"


def test_the_tooltip_names_the_agent(page, sai):
    web, _ = two_tabs(page, sai)
    web.started_agent = "claude"
    web.attention.emit("bell")
    assert tab(page, web)[1].endswith("\nclaude is waiting for you")


def test_the_current_tab_of_the_window_the_human_works_in_is_never_marked(page, sai):
    web, api = two_tabs(page, sai)
    api.attention.emit("bell")
    assert tab(page, api)[0] == "api" and not api.asks
    page.watching = False  # the human is in another window: the current tab is marked too
    api.attention.emit("bell")
    assert tab(page, api)[0] == "api (?)"


def test_the_mark_goes_when_the_human_shows_the_tab(page, sai):
    web, api = two_tabs(page, sai)
    web.attention.emit("bell")
    page.tabs.setCurrentWidget(web)
    assert tab(page, web)[0] == "web" and not web.asks
    assert not tab(page, web)[1].endswith("is waiting for you")
    assert tab(page, web)[2] != QColor(theme.color("warn"))


def test_the_mark_stays_while_the_window_is_not_the_humans_and_goes_when_it_is(page, sai):
    web, api = two_tabs(page, sai)
    page.watching = False
    web.attention.emit("bell")
    page.tabs.setCurrentWidget(web)  # (shown, but they are not looking: another window)
    assert web.asks
    page.watching = True
    page.seen_current()
    assert not web.asks and tab(page, web)[0] == "web"


def test_the_mark_goes_when_the_human_types_in_the_tab(page, sai):
    web, _ = two_tabs(page, sai)
    web.attention.emit("bell")
    web.typed.emit()
    assert tab(page, web)[0] == "web"


def test_the_mark_goes_when_the_command_ends(page, sai):
    web, _ = two_tabs(page, sai)
    web.attention.emit("bell")
    page._ended(web, 0)
    assert not web.asks and "(?)" not in tab(page, web)[0] and tab(page, web)[0].endswith("(ended)")


def test_the_saved_titles_never_hold_the_mark(page, sai, tmp_path):
    page.store = state.State(tmp_path / "state.json")
    web, _ = two_tabs(page, sai)
    web.attention.emit("bell")
    assert page.tabs.tabText(page.tabs.indexOf(web)) == "web (?)"
    assert [e["title"] for e in page.remembered()] == ["web", "api"]
    page.save_tabs()
    assert [e["title"] for e in page.store.data["terminal-tabs"]] == ["web", "api"]
    assert page.tab_text(web) == "web"
    page.store = None


def test_a_rename_keeps_the_mark_after_the_new_title(page, sai):
    web, _ = two_tabs(page, sai)
    web.attention.emit("bell")
    page.relabel(web, "frontend")
    assert page.tabs.tabText(page.tabs.indexOf(web)) == "frontend (?)" and web.label == "frontend"
    assert [e["title"] for e in page.remembered()] == ["frontend", "api"]


def test_a_change_of_theme_colours_the_mark_again(page, sai):
    web, _ = two_tabs(page, sai)
    web.attention.emit("bell")
    page.tabs.tabBar().setTabTextColor(page.tabs.indexOf(web), QtWidgets.QApplication.palette().color(
        page.tabs.tabBar().foregroundRole()))
    page.mark_asks_color(web)
    assert tab(page, web)[2] == QColor(theme.color("warn"))


def test_the_mark_with_the_remote_tooltip_prefix_stays_whole(page, sai):
    web, _ = two_tabs(page, sai)
    page.tabs.setTabToolTip(page.tabs.indexOf(web), "On ct1: attach web")
    web.attention.emit("bell")
    page.mark_where(web)
    page.set_asks(web, False)
    assert page.tabs.tabToolTip(page.tabs.indexOf(web)) == "On ct1: attach web"


def test_a_bell_in_the_output_of_the_command_marks_the_tab(page, tmp_path, wait):
    """The real path: the command writes the bell to its terminal."""
    script = tmp_path / "ring.sh"
    script.write_text("#!/bin/sh\nsleep 1.5\nprintf 'ready\\a'\nexec sleep 60\n")
    script.chmod(0o755)
    first = open_tab(page, [str(script)], "ringer")
    other = open_tab(page, ["sh", "-c", "sleep 60"], "other")
    page.tabs.setCurrentWidget(other)
    assert wait(lambda: first.asks, 15), "the bell of the command marks its tab"
    assert page.tabs.tabText(page.tabs.indexOf(first)) == "ringer (?)"


def test_a_question_on_the_screen_marks_the_tab_of_a_start_when_the_output_is_quiet(page, sai, monkeypatch):
    web, api = two_tabs(page, sai)
    assert web.watch_screen, "the tab of a start reads its screen"
    asked = []
    monkeypatch.setattr(web, "read_screen", lambda callback: (asked.append(1), callback(CLAUDE)))
    web.quiet.emit()
    assert asked == [1] and web.asks
    # A tab that is marked is not read again; the current tab is not read at all.
    web.quiet.emit()
    assert asked == [1]
    monkeypatch.setattr(api, "read_screen", lambda callback: asked.append(2))
    api.quiet.emit()
    assert asked == [1]


def test_normal_output_does_not_mark_the_tab_of_a_start(page, sai, monkeypatch):
    web, api = two_tabs(page, sai)
    monkeypatch.setattr(web, "read_screen", lambda callback: callback("$ make\ncc -o app main.c\nDo you want to proceed?\n"))
    web.quiet.emit()
    assert not web.asks


def test_a_tab_of_no_start_does_not_read_its_screen(page):
    build = open_tab(page, ["sh", "-c", "sleep 60"], "build")
    assert not build.watch_screen


def test_the_screen_is_read_from_the_page(page, sai, wait):
    web, _ = two_tabs(page, sai)
    got = []
    assert wait(lambda: (web.read_screen(got.append) or True) and got, 15)
    assert isinstance(got[0], str)



def test_the_views_title_is_the_name_without_the_waiting_mark(page, sai):
    """Review 2026-12-02 r3-10: TerminalView.title() is read for a name (the log line of a closing tab, the clipboard
    question, "Paste into <tab>"): it must not carry the " (?)" of a tab that waits."""
    web, _ = two_tabs(page, sai)
    name = web.title()
    web.attention.emit("bell")
    assert page.tabs.tabText(page.tabs.indexOf(web)).endswith(" (?)")
    assert web.title() == name and not web.title().endswith("(?)")
