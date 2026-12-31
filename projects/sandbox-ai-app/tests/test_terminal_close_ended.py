"""The shells of the Terminals page close after their end, and Ctrl+W closes an ended tab (the user, 2026-12-30, 0.2.90:
"in .90 gibt es noch shell fenster in den terminals die sich nicht autom nach 5s schliessen wenn man sie beendet hat,
es gibt auch kein fallback wie strg+w um ein beendetes fenster zu schliessen warum nicht?").

- A human's shell ends with the exit status of its last command (exit after a failing command, Ctrl+D after Ctrl+C):
  its tab stayed as "(failed)". An ended shell is ended: it closes (the status in the log), unless the shell itself
  could not start (no such start, the connection refused, the relay gone: then it stays with the message).
- Every shell kind: `sandbox-ai shell` with options or HOST:NAME, an installed sandbox-ai of another name or path, a
  shell over SSH with more words, the Terminals page's Shell on this machine, the wand's shells inside a tab, panes.
- Ctrl+W closes an ended tab from wherever the focus is in the page (the terminal itself too); a host shell shown in
  its agent's tab that ended too. The tab's middle click closes as its [x] does.
- The countdown is seen: "The shell ended: it closes in 3 s." with Keep it open and Close now.

Real terminal tabs (offscreen QtWebEngine, the stand-in xterm.js) and a stand-in sandbox-ai."""
import base64
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from conftest import open_tab  # noqa: E402
from sandbox_ai_app import host_shell as H, widgets  # noqa: E402
from test_host_shell_in_tab import agent_tab  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401
from test_terminal_tab_session import page  # noqa: E402,F401

# The stand-in's shell: MODE human - a prompt, the human's line, then the status of its last command (CODE); refused -
# the launcher's refusal before any shell ran; gone - the relay went under the human's shell (the sandbox ended).
SHELL = """#!/bin/sh
for word in "$@"; do [ "$word" = shell ] && found=1; done
[ -n "$found" ] || exec sleep 60
case "${MODE:-human}" in
  refused) echo "sandbox-ai shell: error: no start named web (sandbox-ai list)" >&2; exit 1 ;;
  gone) printf '$ '; read line; echo "agent-sandbox: the shell in web ended without its exit status"; exit 255 ;;
  *) printf '$ '; read line; exit "${CODE:-0}" ;;
esac
"""


@pytest.fixture
def shells(page, sai, tmp_path, monkeypatch):
    """The page with a sandbox-ai whose `shell` is SHELL; the countdown short."""
    from sandbox_ai_app import terminal as T
    monkeypatch.setattr(T, "AUTO_CLOSE_MS", 1000)
    script = tmp_path / "bin" / "sandbox-ai"
    script.write_text(SHELL)
    page.show()
    return page


def typed(view, text="exit\r"):
    """TEXT typed by the human into VIEW's terminal (as xterm.js hands it on)."""
    view.bridge.write(base64.b64encode(text.encode()).decode())


def ended(view, wait):
    assert wait(lambda: not view.running, 10), "the shell did not end"


# -- 1. the human's shell that ended with another status than 0 --


@pytest.mark.parametrize("code", ["1", "130", "127"])
def test_a_shell_the_human_ended_after_a_failing_command_closes(shells, sai, wait, monkeypatch, code):
    monkeypatch.setenv("CODE", code)
    view = open_tab(shells, sai.command("shell", "web"), "shell: web")
    typed(view)
    ended(view, wait)
    assert wait(lambda: shells.index_of(view) < 0, 10), f"the shell's tab stayed after exit status {code}"


def test_the_countdown_is_seen_and_keep_it_open_keeps_the_tab(shells, sai, wait, monkeypatch):
    monkeypatch.setenv("CODE", "1")
    view = open_tab(shells, sai.command("shell", "web"), "shell: web")
    typed(view)
    ended(view, wait)
    assert wait(lambda: view.bar.isVisible() and "closes in" in view.bar.label.text(), 5), view.bar.label.text()
    assert view.bar.label.text().startswith("The shell ended: it closes in")
    assert view.bar.choices() == ["Keep it open", "Close now"]
    view.keep_open()
    time.sleep(1.5)
    QApplication.processEvents()
    assert shells.index_of(view) >= 0, "kept open"


@pytest.mark.parametrize("mode", ["refused", "gone"])
def test_a_shell_that_could_not_start_or_lost_its_sandbox_stays_with_its_message(shells, sai, wait, monkeypatch,
                                                                                 mode):
    monkeypatch.setenv("MODE", mode)
    view = open_tab(shells, sai.command("shell", "web"), "shell: web")
    if mode == "gone":
        typed(view, "ls\r")
    ended(view, wait)
    time.sleep(1.5)
    QApplication.processEvents()
    index = shells.index_of(view)
    assert index >= 0 and shells.tabs.tabText(index).endswith("(failed)"), "its message went with the tab"
    shells.update_close_key()
    assert shells.close_key.isEnabled(), "Ctrl+W closes it"


def test_a_refusal_after_the_human_answered_its_question_stays(shells, sai, tmp_path, wait, monkeypatch):
    """`sandbox-ai shell` asks first (resume a stopped session? [y/N]): N, then its refusal - the human typed, no
    shell ran."""
    (tmp_path / "bin" / "sandbox-ai").write_text(
        "#!/bin/sh\nprintf 'Session web is stopped: resume it to open the shell? [y/N] '; read answer\n"
        "echo 'sandbox-ai shell: error: Session web is stopped; resume it with: sandbox-ai resume web' >&2; exit 1\n")
    view = open_tab(shells, sai.command("shell", "web"), "shell: web")
    assert wait(lambda: b"[y/N]" in view.bridge.recent, 10), "the question never came"
    typed(view, "n\r")
    ended(view, wait)
    time.sleep(1.5)
    QApplication.processEvents()
    assert shells.index_of(view) >= 0


# -- 2. every shell kind --


@pytest.mark.parametrize("argv", [
    ["/usr/local/bin/sandbox-ai", "shell", "web"],
    ["/usr/bin/python3", "-I", "/opt/sandbox-ai/main.py", "shell", "web"],
    ["/home/alice/Apps/sandbox-ai-0.2.90-x86_64.AppImage", "shell", "web"],
    ["/usr/bin/python3", "/home/alice/bin/sandbox-ai.pyz", "shell", "web"],
    ["/home/alice/.local/bin/vivar", "shell", "web"],
    ["sandbox-ai", "shell", "nas:web"],
    ["sandbox-ai", "shell", "--root", "web"],
    ["sandbox-ai", "shell", "-n", "web"],
    ["sandbox-ai", "shell", "web", "--", "bash", "-l"],
    ["sandbox-ai", "--debug", "shell", "web"],
    ["ssh", "-tt", "u@host", "exec sandbox-ai shell web"],
    ["ssh", "-tt", "u@host", "exec sandbox-ai shell --root web"],
    ["ssh", "-tt", "-p", "2222", "u@host", "if command -v sandbox-ai >/dev/null; then exec sandbox-ai shell -n web; "
                                          "else exec ~/.local/bin/sandbox-ai shell -n web; fi"],
])
def test_every_kind_of_shell_command_is_a_shell_tab(terminal, argv):
    assert terminal.shell_tab(argv), argv


@pytest.mark.parametrize("argv", [
    ["sandbox-ai", "shell", "web", "--", "ls", "-l"],
    ["sandbox-ai", "build"],
    ["sh", "-c", "exit 0"],
    ["ssh", "-tt", "u@host", "exec sandbox-ai doctor"],
    ["sandbox-ai", "attach", "shell"],
])
def test_a_command_is_no_shell_tab(terminal, argv):
    assert not terminal.shell_tab(argv), argv


def test_an_installed_sandbox_ai_of_another_path_closes_its_shell_tab(shells, tmp_path, wait, monkeypatch):
    app = tmp_path / "bin" / "sandbox-ai-0.2.90-x86_64.AppImage"
    app.write_text(SHELL)
    app.chmod(0o755)
    monkeypatch.setenv("CODE", "2")
    view = open_tab(shells, [str(app), "shell", "--root", "web"], "shell: web")
    typed(view)
    ended(view, wait)
    assert wait(lambda: shells.index_of(view) < 0, 10), "the AppImage's shell stayed"


def test_shell_on_this_machine_closes_after_the_human_ended_it(shells, tmp_path, wait, monkeypatch):
    shell = tmp_path / "myshell"
    shell.write_text("#!/bin/sh\nprintf '$ '; read line; exit 1\n")
    shell.chmod(0o755)
    monkeypatch.setenv("SHELL", str(shell))
    shells.host_shells.open_host("local")
    assert wait(lambda: any(H.of(shells.tabs.widget(i)) for i in range(shells.tabs.count())), 30)
    view = next(shells.tabs.widget(i) for i in range(shells.tabs.count()) if H.of(shells.tabs.widget(i)))
    typed(view)
    ended(view, wait)
    assert wait(lambda: shells.index_of(view) < 0, 10), "the host shell's tab stayed after exit status 1"


def inside_shell(page, sai, wait, agent=None):
    """The wand's Shell in the sandbox inside the agent's tab AGENT (made when None), shown there."""
    agent = agent or agent_tab(page, sai)
    before = len(agent.inside)
    page.host_shells.open_sandbox(page.known["session:work"], into=agent)
    assert wait(lambda: len(agent.inside) == before + 1, 30), "no shell inside the tab"
    inner = agent.inside[-1]
    page.host_shells.show_inside(agent, inner)
    return agent, inner


def test_the_wands_shell_inside_an_agents_tab_closes_after_the_human_ended_it(shells, sai, wait, monkeypatch):
    monkeypatch.setenv("CODE", "1")
    agent, inner = inside_shell(shells, sai, wait)
    typed(inner)
    ended(inner, wait)
    assert wait(lambda: inner not in agent.inside, 10), "the shell inside the agent's tab stayed"
    assert shells.index_of(agent) >= 0 and agent.running, "the agent's tab stays"


def test_ctrl_w_closes_the_ended_shell_shown_in_a_running_agents_tab(shells, sai, wait, monkeypatch):
    """A shell inside that could not start stays: Ctrl+W, the keyboard in its terminal, closes it - not the agent."""
    monkeypatch.setenv("MODE", "refused")
    agent, inner = inside_shell(shells, sai, wait)
    ended(inner, wait)
    QApplication.processEvents()
    assert inner in agent.inside
    target = focus_proxy(inner, wait)
    QTest.keyClick(target, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
    assert wait(lambda: inner not in agent.inside, 5), "Ctrl+W did not close the ended shell"
    assert shells.index_of(agent) >= 0 and agent.running


def test_a_pane_whose_shell_the_human_ended_closes(shells, sai, wait, monkeypatch):
    from sandbox_ai_app import terminal_panes as P
    agent = agent_tab(shells, sai)
    monkeypatch.setenv("CODE", "1")
    P.split(shells, agent, P.RIGHT)
    assert wait(lambda: agent.panes is not None and agent.panes.count() == 2, 30)
    pane = agent.panes.terminals()[1]
    typed(pane)
    ended(pane, wait)
    assert wait(lambda: not P.has_panes(agent), 10), "the pane stayed"
    assert shells.index_of(agent) >= 0


def test_ctrl_w_closes_an_ended_pane_of_a_running_tab(shells, sai, wait, monkeypatch):
    from sandbox_ai_app import terminal_panes as P
    monkeypatch.setenv("MODE", "refused")
    agent = agent_tab(shells, sai)
    P.split(shells, agent, P.RIGHT)
    assert wait(lambda: agent.panes is not None and agent.panes.count() == 2, 30)
    pane = agent.panes.terminals()[1]
    ended(pane, wait)
    agent.panes.focus(agent.panes.frame_of(pane))
    target = focus_proxy(pane, wait)
    QTest.keyClick(target, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
    assert wait(lambda: not P.has_panes(agent), 5), "Ctrl+W did not close the ended pane"
    assert shells.index_of(agent) >= 0 and agent.running


def test_ctrl_w_closes_the_window_of_an_ended_shell(shells, sai, wait, monkeypatch):
    monkeypatch.setenv("MODE", "refused")
    agent, inner = inside_shell(shells, sai, wait)
    ended(inner, wait)
    frame = shells.host_shells.to_window(inner)
    assert frame is not None
    target = focus_proxy(inner, wait)
    QTest.keyClick(target, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
    assert wait(lambda: frame not in shells.host_shells.frames, 5), "Ctrl+W did not close the ended shell's window"


# -- 3. Ctrl+W --


def focus_proxy(view, wait):
    """The widget that has the keyboard in VIEW's terminal (QtWebEngine's: the web view's focus proxy)."""
    view.window().activateWindow()
    view.view.setFocus()
    assert wait(lambda: QApplication.focusWidget() is not None and view.isAncestorOf(QApplication.focusWidget()), 10)
    return QApplication.focusWidget()


def test_ctrl_w_in_the_terminal_of_an_ended_tab_closes_it(shells, wait, monkeypatch):
    view = open_tab(shells, ["sh", "-c", "printf '$ '; read line; exit 3"], "build")
    target = focus_proxy(view, wait)
    typed(view, "\r")
    ended(view, wait)
    assert shells.index_of(view) >= 0, "a command's tab stays with its output"
    QTest.keyClick(target, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
    assert wait(lambda: shells.index_of(view) < 0, 5), "Ctrl+W in the ended terminal did not close its tab"


def test_ctrl_w_stays_the_programs_while_it_runs(shells, wait):
    view = open_tab(shells, ["sh", "-c", "sleep 60"], "build")
    target = focus_proxy(view, wait)
    QTest.keyClick(target, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
    QApplication.processEvents()
    assert shells.index_of(view) >= 0


def test_ctrl_w_closes_a_tab_that_ended_while_another_was_shown(shells, wait):
    first = open_tab(shells, ["sh", "-c", "printf '$ '; read line; exit 3"], "build")
    second = open_tab(shells, ["sh", "-c", "sleep 60"], "other")
    typed(first, "\r")
    ended(first, wait)
    shells.tabs.setCurrentWidget(first)
    target = focus_proxy(first, wait)
    QTest.keyClick(target, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
    assert wait(lambda: shells.index_of(first) < 0, 5)
    assert shells.index_of(second) >= 0


def test_the_tab_menus_close_and_a_middle_click_close_an_ended_tab_and_ask_about_a_running_one(shells, wait,
                                                                                               monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    running = open_tab(shells, ["sh", "-c", "sleep 60"], "build")
    done = open_tab(shells, ["sh", "-c", "exit 4"], "done")
    ended(done, wait)
    bar = shells.tabs.tabBar()
    QTest.mouseClick(bar, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier,
                     bar.tabRect(shells.index_of(done)).center())
    assert wait(lambda: shells.index_of(done) < 0, 5), "the middle click did not close the ended tab"
    QTest.mouseClick(bar, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier,
                     bar.tabRect(shells.index_of(running)).center())
    assert shells.index_of(running) >= 0 and widgets.SHOWN[-1][1] == "The command in this tab still runs. End it?"
    done = open_tab(shells, ["sh", "-c", "exit 4"], "done")
    ended(done, wait)
    shown = len(widgets.SHOWN)
    entry = [e for e in shells.tab_actions(shells.index_of(done)) if e and e[0] == "Close tab"][0]
    entry[3]()
    assert shells.index_of(done) < 0 and len(widgets.SHOWN) == shown, "its menu's Close tab: closed, nothing asked"
