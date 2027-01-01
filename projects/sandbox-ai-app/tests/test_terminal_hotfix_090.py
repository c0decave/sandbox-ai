"""Hotfix 0.2.90, the terminal tabs (the user, 2026-12-28):

- "kopieren aus den agenten in terminals geht auch nicht, auch nicht mit rechter maustaste nach markierung": where the
  agent has the mouse (Claude Code's fullscreen mode; tmux passes a pane's mouse reports on even with its mouse off),
  a drag marks text in the agent itself, which copies it with OSC 52 - xterm.js has no selection then, so the right
  click's Copy (and Ctrl+Shift+C) had nothing to copy. They copy what the program copied last, as its bar's Copy does.
- "geschlossene shell sessions schliessen sich nicht mehr automatisch, wo ist das x, ctrl w geht auch nicht": a shell
  that left a job running in the background ended, but the job kept the tab's terminal open, so the tab never saw its
  end (no "(ended)", Ctrl+W was the terminal's, no closing by itself); and the tab of `sandbox-ai shell NAME` stayed
  after its shell ended well (only an attach's tab closed by itself).

Real terminal tabs, offscreen (the vendored xterm.js where there is one)."""
import base64
import time

import pytest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QTabBar

from conftest import open_tab  # noqa: F401
from test_terminal_copy_menu import ROW_Y, drag, entry, right_click, surface, vendored  # noqa: F401
from test_terminal_reopen import sai, stub_web  # noqa: F401
from test_terminal_tab_session import page  # noqa: F401
from test_terminal_tools import clipboard, js, open_view, screen, settings, terminal  # noqa: F401


def osc52(text):
    return b"\x1b]52;c;" + base64.b64encode(text.encode()) + b"\x07"


MOUSE_ON = "printf '\\033[?1000h\\033[?1002h\\033[?1006h'; "


# -- copying what the agent marked itself --


def test_a_right_click_copies_what_the_agent_marked_and_copied_itself(terminal, vendored, wait, settings):  # noqa: F811
    view = open_view(terminal, vendored, wait, ["sh", "-c", MOUSE_ON + "echo HELLOWORLD; stty -echo -icanon; cat -v"])
    try:
        assert screen(view, wait, "HELLOWORLD")
        widget = surface(view)
        clipboard().setText("before")
        drag(widget, 8, 90, Qt.KeyboardModifier.NoModifier, wait)  # (the agent has the mouse: the drag is its)
        assert '"selection":false' in js(view, wait, "window.sandboxTerminal.menuState()")
        view.bridge._send(osc52("marked in the agent"))  # (its copy of what it marked)
        assert wait(lambda: view.bar.choices())
        menu = right_click(widget, wait)
        copy = entry(menu, "Copy")
        assert copy.isEnabled(), "Copy is disabled although the agent copied what was marked"
        copy.trigger()
        assert wait(lambda: clipboard().text() == "marked in the agent", 5), clipboard().text()
        assert not view.bar.choices(), "the question of that copy is answered with it"
        menu.close()
    finally:
        view.close_terminal()


def test_ctrl_shift_c_copies_what_the_agent_copied_when_nothing_is_marked_here(terminal, vendored, wait,  # noqa: F811
                                                                               settings):
    view = open_view(terminal, vendored, wait, ["sh", "-c", "echo READY; stty -echo; sleep 30"])
    try:
        assert screen(view, wait, "READY")
        clipboard().setText("before")
        view.bridge._send(osc52("agent copy"))
        assert wait(lambda: view.bar.choices())
        surface(view).setFocus()
        js(view, wait, "window.sandboxTerminal.clearSelection(); document.querySelector('textarea') && "
                       "document.querySelector('textarea').focus(); 1")
        QTest.keyClick(surface(view), Qt.Key.Key_C,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        assert wait(lambda: clipboard().text() == "agent copy", 5), clipboard().text()
    finally:
        view.close_terminal()


def test_the_program_copy_is_offered_for_a_while_only(terminal, vendored, wait, settings, monkeypatch):  # noqa: F811
    from sandbox_ai_app import terminal_tools
    view = open_view(terminal, vendored, wait, ["sh", "-c", "sleep 30"])
    try:
        assert view.helper.program_copy() is None and view.menu_actions({})[0][1] is False
        view.bridge._send(osc52("fresh"))
        assert wait(lambda: view.helper.program_copy() == "fresh")
        assert view.menu_actions({})[0][1] is True
        monkeypatch.setattr(terminal_tools, "PROGRAM_COPY_SECONDS", 0)
        time.sleep(0.01)
        assert view.helper.program_copy() is None and view.menu_actions({})[0][1] is False
    finally:
        view.close_terminal()


def test_copy_never_takes_a_program_copy_the_human_ignored_or_did_not_see(terminal, vendored, wait,  # noqa: F811
                                                                         settings):
    """Ctrl+Shift+C and the menu's Copy with nothing marked took the program's last copy without a preview - also one
    the human chose Ignore for: only while its question (with its preview) is in view, never after Ignore or once the
    question is gone (0.2.90 review L7)."""
    view = open_view(terminal, vendored, wait, ["sh", "-c", "echo READY; stty -echo; sleep 30"])
    try:
        assert screen(view, wait, "READY")
        clipboard().setText("before")
        view.bridge._send(osc52("ignored copy"))
        assert wait(lambda: view.bar.choices())
        assert view.helper.program_copy() == "ignored copy"
        view.bar.choose("Ignore")
        assert view.helper.program_copy() is None and view.menu_actions({})[0][1] is False
        assert view.helper.copyProgram() is False and clipboard().text() == "before"
        view.bridge._send(osc52("not seen"))
        assert wait(lambda: view.bar.choices())
        view.bar.dismiss()  # (gone without an answer: Escape, another question)
        assert view.helper.program_copy() is None and clipboard().text() == "before"
    finally:
        view.close_terminal()


# -- a shell's end --


def test_a_shell_that_left_a_job_in_the_background_ends_its_tab(terminal, stub_web, wait):  # noqa: F811
    """(set -m: job control, as an interactive shell has it - the job is in a process group of its own, so the end of
    the shell sends it no hang-up, and it keeps the terminal open)"""
    view = open_view(terminal, stub_web, wait, ["sh", "-c", "set -m; sleep 60 & echo started; exit 0"])
    try:
        assert wait(lambda: not view.bridge.running, 8), "the tab never saw its shell end (its job holds the terminal)"
        assert view.bridge.status == 0
    finally:
        view.close_terminal()


def test_a_tab_whose_command_ended_shows_what_its_child_still_writes(terminal, vendored, wait):  # noqa: F811
    """The command ended, a child it left writes on for a moment (the end of a build): the tab ended 0.5 s after the
    command, cutting that off. It ends once its terminal has been quiet EXIT_QUIET s, EXIT_HOLD s at most - one that
    writes on and on keeps no ended tab open (0.2.90 review L8)."""
    from sandbox_ai_app import pty_bridge
    view = open_view(terminal, vendored, wait, ["sh", "-c", "set -m; (for i in 1 2 3 4 5; do echo LINE$i; sleep 0.3; "
                                                            "done; echo LAST; sleep 60) & exit 0"])
    try:
        assert wait(lambda: not view.bridge.running, 8)
        assert view.bridge.status == 0 and screen(view, wait, "LAST"), "the child's last lines were cut off"
    finally:
        view.close_terminal()
    # (it writes for as long as its terminal is there: `while :` wrote on into a closed one, a process waking ten
    # times a second left behind by every run of this test)
    talker = open_view(terminal, vendored, wait, ["sh", "-c", "set -m; (while echo x; do sleep 0.1; done) & exit 0"])
    try:
        begun = time.monotonic()
        assert wait(lambda: not talker.bridge.running, 8), "a child that writes on and on kept the ended tab open"
        assert time.monotonic() - begun < pty_bridge.EXIT_HOLD + 3
    finally:
        talker.close_terminal()


def test_the_tab_of_sandbox_ai_shell_closes_by_itself_after_a_good_end(page, sai, wait, tmp_path,  # noqa: F811
                                                                      monkeypatch):
    from sandbox_ai_app import terminal as T
    monkeypatch.setattr(T, "AUTO_CLOSE_MS", 50)
    script = tmp_path / "bin" / "sandbox-ai"
    script.write_text("#!/bin/sh\n[ \"$1\" = shell ] && { sleep 0.5; exit \"${CODE:-0}\"; }\nexec sleep 60\n")
    assert T.shell_tab(sai.command("shell", "web")) and T.shell_tab(["ssh", "-tt", "u@h", "exec sandbox-ai shell web"])
    assert not T.shell_tab(sai.command("shell", "web", "--", "ls")) and not T.shell_tab(["sh", "-c", "exit 0"])
    view = open_tab(page, sai.command("shell", "web"), "shell: web")
    holder = page.tabs.tabBar().tabButton(page.tabs.indexOf(view), QTabBar.ButtonPosition.RightSide)
    assert getattr(holder, "close_button", None) is not None, "the tab has its [x]"
    assert wait(lambda: page.tabs.count() == 0, 10), "the shell's tab stayed after its shell ended well"
    monkeypatch.setenv("CODE", "1")
    view = open_tab(page, sai.command("shell", "web"), "shell: web")
    assert wait(lambda: not view.running, 10)
    time.sleep(0.2)
    page.update_close_key()
    assert page.tabs.count() == 1 and page.close_key.isEnabled(), "a failed one stays, Ctrl+W closes it"
    page.close_ended_tab()
    assert page.tabs.count() == 0


# -- the clipboard filter on a host (0.2.90 review M3) --


@pytest.mark.parametrize("version, sent", [(None, False), ("0.2.79", False), ("0.1.190", False), ("0.2.80", True),
                                           ("0.2.90", True)])
def test_a_tab_on_a_host_passes_the_clipboard_filter_only_to_one_that_knows_it(monkeypatch, version, sent):
    """A sandbox-ai before 0.2.80 reads an unknown filter value as "strict", which also holds back the terminal's
    answers to a program's queries (crossterm agents hang): the tab's attach on a host sends "clipboard" only where the
    host's last status says it takes it - none where its version is not known."""
    from types import SimpleNamespace
    from sandbox_ai_app import backend
    from test_remote_start_tab import hosts_module
    hosts = hosts_module(None)
    given = []
    monkeypatch.delenv("SANDBOX_AI_TERMINAL_FILTER", raising=False)
    monkeypatch.setattr(hosts, "argv", lambda name, args, tty=False, env=None: given.append(env) or ["ssh", name])
    monkeypatch.setattr(hosts, "known_version", lambda name, path=None: (version, hosts.version_key(version))
                        if version else (None, None))
    backend.SandboxAI.host_terminal(SimpleNamespace(module=lambda name: hosts), "lab", "attach", "web")
    assert ((given[-1] or {}).get("SANDBOX_AI_TERMINAL_FILTER") == "clipboard") is sent, given


def test_a_preview_names_what_hides_or_turns_text_around():
    """The question's preview of a paste or a program's copy: a bidi override or a zero-width character is named, as
    the web page's copy bar names it (0.2.90 review M2)."""
    from sandbox_ai_app.terminal_tools import preview
    assert preview("a\nb\x1bc\u202Eevil\u200Bz") == "a⏎b␛c⟨U+202E⟩evil⟨U+200B⟩z"
