"""Terminals in split panes (user 2026-12-17: "terminals: several windows as panes side by side and one below the other,
also for the shells"): an agent's tab, a shell in the sandbox and a host shell split right and down, again and again; the
new pane is a shell in the sandbox of the same session (or, chosen, on the host); each pane has its own focus and closes
on its own, the tab with its last; the splitter handles resize; closing, undocking and attaching again keep the panes in
order. Real terminal tabs (offscreen QtWebEngine, a stand-in xterm.js), driven through the menu entries and the keys."""
import re
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QContextMenuEvent, QKeySequence  # noqa: E402
from PySide6.QtWidgets import QSplitter  # noqa: E402
from sandbox_ai_app import host_shell as H, terminal_panes as P, widgets  # noqa: E402
from test_host_shell import host_shell_view, page, session  # noqa: E402,F401
from test_host_shell_in_tab import _instance, agent_tab, choose, wand_entry  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401

HERE = Path(__file__).resolve().parent


def split(page, wait, view, text, count):
    """The menu entry TEXT of VIEW's wand chosen: COUNT panes are in its tree."""
    choose(page, view, text)
    assert wait(lambda: view.panes is not None and view.panes.count() == count, 30), f"no pane after {text!r}"
    return view.panes


def shapes(tree):
    """The tree as nested lists: "o" the view's own terminal, a number for each pane, "|" side by side, "-" stacked."""
    names = {id(tree.owner): "o"}
    for number, terminal in enumerate((t for t in tree.terminals() if t is not tree.owner), 1):
        names[id(terminal)] = str(number)

    def walk(widget):
        if isinstance(widget, P.PaneFrame):
            return names[id(widget.terminal)]
        mark = "|" if widget.orientation() == Qt.Orientation.Horizontal else "-"
        return "(" + mark.join(walk(widget.widget(i)) for i in range(widget.count())) + ")"
    return walk(tree.root)


def test_split_right_puts_a_sandbox_shell_of_the_same_session_beside_the_agent(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    count = page.tabs.count()
    tree = split(page, wait, view, "Split right", 2)
    pane = tree.terminals()[1]
    assert page.tabs.count() == count, "no new tab"
    assert shapes(tree) == "(o|1)" and isinstance(tree.root, QSplitter)
    assert tree.root.orientation() == Qt.Orientation.Horizontal
    assert pane.argv == sai.command("shell", "work"), "what the Sessions page's Shell opens"
    assert H.of(pane).sandboxed and pane.running and P.is_pane(pane) and pane.pane_owner is view
    assert pane.host_header.title.property("role") != "notice-error", "under the agent's rules: no warning"
    assert not pane.host_header.button.isVisibleTo(pane.host_header), "a pane is not undocked"
    assert view.view.isVisibleTo(view) and pane.view.isVisibleTo(view), "both terminals are on the screen"
    assert tree.root.widget(0).terminal is view and tree.root.widget(1).terminal is pane
    assert view.inside == [], "a pane is no shell icon of the tab"


def test_split_down_splits_the_pane_that_has_the_keyboard_and_nests(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    tree = split(page, wait, view, "Split right", 2)
    assert tree.focused().terminal is tree.terminals()[1], "the new pane has the keyboard"
    split(page, wait, view, "Split down", 3)
    assert shapes(tree) == "(o|(1-2))", "the new pane went below the one that had the keyboard"
    tree.focus(tree.frame_of(view))
    split(page, wait, view, "Split down", 4)
    assert shapes(tree) == "((o-3)|(1-2))"
    assert [t is view for t in tree.terminals()].count(True) == 1


def test_the_host_choice_opens_a_shell_on_the_host_in_the_new_pane(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    tree = split(page, wait, view, "Split down with a shell on the host", 2)
    pane = tree.terminals()[1]
    assert not H.of(pane).sandboxed and pane.argv == H.local_argv()
    assert pane.host_header.title.property("role") == "notice-error", "the warning stays on a host shell"
    assert tree.root.orientation() == Qt.Orientation.Vertical and shapes(tree) == "(o-1)"


def test_the_panes_can_be_resized_with_the_splitter_handle(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.resize(1000, 700)
    page.show()
    tree = split(page, wait, view, "Split right", 2)
    qapp.processEvents()
    root = tree.root
    assert root.handleWidth() > 0 and not root.childrenCollapsible()
    assert abs(root.sizes()[0] - root.sizes()[1]) < 80, "equal at first"
    root.setSizes([700, 200])
    qapp.processEvents()
    first, second = root.sizes()
    assert first > 2 * second and root.widget(0).width() > root.widget(1).width()


def test_each_pane_has_its_own_focus_and_the_focused_one_is_marked(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    tree = split(page, wait, view, "Split right", 2)
    own, pane = tree.frame_of(view), tree.frame_of(tree.terminals()[1])
    assert pane.property("focused") is True and own.property("focused") is False
    tree.next()
    assert tree.focused() is own and own.property("focused") is True and pane.property("focused") is False
    assert P.focus_widget(view) is view.view, "choosing the tab gives the keyboard to the pane that had it"
    tree.next(-1)
    assert P.focus_widget(view) is tree.terminals()[1].view
    assert P.leaf_of(page, view) is tree.terminals()[1], "the menu entries act on the pane with the keyboard"
    assert P.leaf_of(page, tree.terminals()[1]) is tree.terminals()[1]


def test_status_and_clipboard_texts_come_from_the_pane_that_acts(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    tree = split(page, wait, view, "Split right", 2)
    pane = tree.terminals()[1]
    seen = []
    view.menu = lambda position: seen.append(("own", position))
    pane.menu = lambda position: seen.append(("pane", position))
    for terminal in (view, pane):  # (the right click on a web view inside its pane's frame reaches its terminal)
        terminal.view.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, terminal.view.rect().center(),
                                                         terminal.view.mapToGlobal(terminal.view.rect().center())))
    assert [name for name, _ in seen] == ["own", "pane"]
    assert view.helper.view is view and pane.helper.view is pane, "each pane's tools act on that pane"


def test_close_pane_ends_that_pane_only_and_the_last_one_leaves_a_plain_view(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    tree = split(page, wait, view, "Split right", 2)
    split(page, wait, view, "Split down", 3)
    one, two = tree.terminals()[1:]
    bridge = two.bridge
    assert P.close_pane(page, two, ask=False)
    assert tree.count() == 2 and shapes(tree) == "(o|1)" and wait(lambda: not bridge.running, 20)
    assert one.running and view.running, "the others go on"
    assert P.close_pane(page, one, ask=False)
    assert tree.count() == 0 and tree.root is None and P.body(view) is view.view
    assert view.view.isVisibleTo(view) and view.layout().indexOf(view.view) >= 0, "the agent's window as it was"
    wait(lambda: False, 0.4)  # (what is done later when the last pane went: the tab must not go with a view that is left)
    assert page.tabs.indexOf(view) >= 0, "the agent's tab stays"
    split(page, wait, view, "Split down", 1 + 1)  # (and splits again)
    assert shapes(view.panes) == "(o-1)"


def test_a_running_pane_asks_before_it_ends(page, qapp, wait, sai, monkeypatch):
    view = agent_tab(page, sai)
    tree = split(page, wait, view, "Split right", 2)
    pane = tree.terminals()[1]
    asked = []
    monkeypatch.setattr(widgets, "ask_first", lambda *args, **kwargs: asked.append(args[3]) or False)
    assert P.close_pane(page, pane) is False and tree.count() == 2 and pane.running
    assert asked == ["The command in this pane still runs. End it?"]


def test_the_session_s_own_terminal_is_not_closed_alone_but_its_panes_are(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    tree = split(page, wait, view, "Split right", 2)
    tree.focus(tree.frame_of(view))
    assert P.close_why(page, view) == "The session's own terminal: close the tab, or the panes beside it"
    entry = [e for e in P.entries(page, view) if e and e[0] == "Close pane"][0]
    assert not entry[1] and "close the tab" in entry[2]
    assert P.close_pane(page, view, ask=False) is False and tree.count() == 2
    tree.focus(tree.frame_of(tree.terminals()[1]))
    assert P.close_why(page, view) is None, "the pane beside it closes alone"


def test_the_last_pane_of_a_shell_tab_closes_the_tab(page, qapp, wait, sai):
    from test_tab_shell_buttons import inside_sandbox
    agent = agent_tab(page, sai)
    page.show()
    shell = inside_sandbox(page, wait, agent)
    page.host_shells.own_tab(shell)
    assert page.tabs.indexOf(shell) >= 0
    shells_entries = {e[0] for e in page.host_shells.actions(shell) if e}
    assert {"Split right", "Split down", "Split right with a shell on the host",
            "Split down with a shell on the host"} <= shells_entries, "the shell tab's right click has them"
    P.split(page, shell, P.RIGHT)
    assert wait(lambda: shell.panes is not None and shell.panes.count() == 2, 30)
    tree, pane = shell.panes, shell.panes.terminals()[1]
    tree.focus(tree.frame_of(shell))
    assert P.close_pane(page, shell, ask=False), "a shell's own terminal can close alone"
    assert tree.count() == 1 and tree.root.terminal is pane and page.tabs.indexOf(shell) >= 0
    assert wait(lambda: not shell.running, 20) and shell.view.parent() is not None
    assert P.close_pane(page, pane, ask=False)
    assert wait(lambda: page.tabs.indexOf(shell) < 0, 10), "the tab went with its last pane"


def test_closing_the_tab_ends_every_pane_and_a_running_one_is_asked_about(page, qapp, wait, sai, monkeypatch):
    from sandbox_ai_app import terminal
    view = agent_tab(page, sai)
    tree = split(page, wait, view, "Split right", 2)
    pane = tree.terminals()[1]
    bridge = pane.bridge
    assert page.host_shells.running_inside(view) == [H.of(pane).title()] and H.of(pane).title() in page.ending()
    page.known["session:work"] = _instance("work", "stopped")  # (its session ended: only the pane is left to ask about)
    asked = []
    monkeypatch.setattr(terminal, "ask_first", lambda *a, **k: asked.append(a[2:4]) or False)
    page.close_tab(page.tabs.indexOf(view))
    assert page.tabs.indexOf(view) >= 0 and bridge.running
    assert asked == [("Close terminal", "A shell in this tab still runs. End it?")]
    monkeypatch.setattr(terminal, "ask_first", lambda *a, **k: True)
    page.close_tab(page.tabs.indexOf(view))
    assert page.tabs.indexOf(view) < 0 and wait(lambda: not bridge.running, 20), "the pane ended with its tab"


def test_a_shell_with_panes_in_its_own_window_and_back_keeps_them(page, qapp, wait, sai):
    from test_tab_shell_buttons import inside_sandbox
    agent = agent_tab(page, sai)
    page.show()
    shell = inside_sandbox(page, wait, agent)
    P.split(page, shell, P.DOWN)
    assert wait(lambda: shell.panes is not None and shell.panes.count() == 2, 30)
    tree = shell.panes
    frame = page.host_shells.to_window(shell)
    assert frame is not None and shapes(tree) == "(o-1)" and tree.root.isVisibleTo(shell)
    assert page.host_shells.running_titles(), "its pane runs with it"
    page.host_shells.to_tabs(shell)
    assert shell in agent.inside and shapes(tree) == "(o-1)" and tree.terminals()[1].running


def test_the_agents_panes_hide_with_it_when_one_of_its_shells_is_shown(page, qapp, wait, sai):
    from test_tab_shell_buttons import inside_host
    view = agent_tab(page, sai)
    page.show()
    tree = split(page, wait, view, "Split right", 2)
    inside_host(page, wait, view)
    assert view.inside_shown is not None
    assert not tree.root.isVisibleTo(view) and not tree.terminals()[1].isVisibleTo(view), "all panes are hidden"
    page.host_shells.show_inside(view, None)
    assert tree.root.isVisibleTo(view) and tree.terminals()[1].isVisibleTo(view)


def test_attaching_again_keeps_the_panes_beside_the_new_terminal(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    tree = split(page, wait, view, "Split right", 2)
    pane = tree.terminals()[1]
    new = page.replace_view(view, view.argv)
    assert new is not None and new.panes is tree and view.panes is None and tree.owner is new
    assert shapes(tree) == "(o|1)" and tree.root.widget(0).terminal is new
    assert pane.running and pane.pane_owner is new and new.view.isVisibleTo(new)
    assert page.tabs.indexOf(new) >= 0 and page.tabs.indexOf(view) < 0
    P.close_pane(page, pane, ask=False)
    assert P.body(new) is new.view and new.view.isVisibleTo(new)


def test_the_menus_offer_the_splits_with_the_wand_the_tab_and_the_terminal(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    texts = ["Split right", "Split right with a shell on the host", "Split down", "Split down with a shell on the host"]
    assert [e[0] for e in page.host_shells.wand_entries(view) if e and "Split" in e[0]] == [
        "Split right", "Split right with a shell on the host", "Split down", "Split down with a shell on the host"]
    group = [g for g in page.tab_menu_entries(page.tabs.indexOf(view)) if isinstance(g, widgets.MenuGroup)][0]
    assert all(text in [e[0] for e in group.entries if e] for text in texts)
    menu = widgets.context_menu(page, page.host_shells.wand_entries(view))
    assert all(not a.icon().isNull() for a in menu.actions() if a.text() in texts + ["Shell in the sandbox"])
    sub = [c for t, e, c in view.menu_actions({}) if isinstance(c, list)][0]
    assert all(text in [e[0] for e in sub if e] for text in texts)
    assert "Close pane" not in [e[0] for e in page.host_shells.wand_entries(view) if e], "no panes yet"
    split(page, wait, view, "Split right", 2)
    pane = view.panes.terminals()[1]
    assert "Close pane" in [e[0] for e in page.host_shells.wand_entries(view) if e]
    names = [text for text, _enabled, callback in pane.menu_actions({}) if callback is not None]
    assert ["Split right", "Split down", "Close pane"] == [n for n in names if n in ("Split right", "Split down",
                                                                                      "Close pane")]
    own_tab = [e[0] for e in page.host_shells.actions(pane) if e]
    assert "Open in its own window" not in own_tab, "a pane has no window of its own"


@pytest.mark.parametrize("state", ["paused", "stopped"])
def test_the_split_entries_are_greyed_out_with_their_reason_and_open_nothing(page, qapp, sai, state):
    view = agent_tab(page, sai, state=state)
    said = []
    page.status_line = said.append
    for text in ("Split right", "Split down", "Split right with a shell on the host"):
        _text, enabled, why, _act, _tip, _icon = wand_entry(page, view, text)
        assert not enabled and "Only while the session runs" in why
    assert P.split(page, view, P.RIGHT) is False and view.panes is None
    assert said and said[-1].startswith("No pane: Only while the session runs")


def test_a_terminal_that_is_no_session_s_has_no_split_entries(page, qapp, sai):
    from conftest import open_tab
    build = open_tab(page, ["sh", "-c", "sleep 60"], "build")
    assert P.entries(page, build) == []
    assert "Only a session's terminal" in P.why_not(page, build, P.RIGHT)


def test_a_host_shell_without_its_session_known_cannot_split_and_says_why(page, qapp, wait, sai):
    from test_host_shell import opened
    shell = opened(page, qapp, wait)
    entries = {e[0]: e for e in P.entries(page, shell) if e}
    assert not entries["Split right"][1] and "Not a session the app knows" in entries["Split right"][2]


def test_the_keys_split_close_and_move_the_focus_and_no_other_key_of_the_app_is_the_same(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    page.tabs.setCurrentWidget(view)
    keys = {key.key().toString(): key for key in page.pane_keys}
    assert set(keys) == {QKeySequence(v).toString() for v in P.KEYS.values()}
    keys["Ctrl+Shift+E"].activated.emit()
    assert wait(lambda: view.panes is not None and view.panes.count() == 2, 30)
    keys["Ctrl+Shift+U"].activated.emit()
    assert wait(lambda: view.panes.count() == 3, 30) and shapes(view.panes) == "(o|(1-2))"
    keys["Ctrl+Shift+P"].activated.emit()
    assert view.panes.focused().terminal is view
    keys["Ctrl+Shift+W"].activated.emit()  # (the session's own terminal: not closed alone)
    assert view.panes.count() == 3
    view.panes.focus(view.panes.frame_of(view.panes.terminals()[2]))
    keys["Ctrl+Shift+W"].activated.emit()
    assert view.panes.count() == 2 and shapes(view.panes) == "(o|1)"
    # not the key of another command of the app (the sources name every one of them)
    for sequence in P.KEYS.values():
        found = []
        for path in sorted((HERE.parent / "sandbox_ai_app").glob("*.py")):
            if path.name in ("terminal_panes.py", "pane_tree.py") or path.parent.name == "lang":  # (KEYS: pane_tree)
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"(QShortcut|QKeySequence|setShortcut|action\(|_KEY|KEYS?)\b.*[\"']" + re.escape(sequence)
                             + r"[\"']", line):
                    found.append(f"{path.name}:{number}")
        assert not found, f"{sequence} is a key of something else too: {found}"


def test_at_most_twelve_panes_in_one_view(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    for count in range(2, P.LEAVES_MAX + 1):
        split(page, wait, view, "Split right" if count % 2 else "Split down", count)
    said = []
    page.status_line = said.append
    assert P.split(page, view, P.RIGHT) is False
    assert said and "12 panes are open here" in said[-1]


def test_every_pane_paints_under_every_theme_and_the_focused_border_follows_the_accent(page, qapp, wait, sai):
    from sandbox_ai_app import theme
    view = agent_tab(page, sai)
    page.resize(900, 500)
    page.show()
    tree = split(page, wait, view, "Split right", 2)
    before = theme.current()
    try:
        for name in [n for n in theme.THEMES if n != "system"]:
            theme.apply(name)
            qapp.processEvents()
            frame = tree.frame_of(tree.terminals()[1])
            image = frame.grab().toImage()
            border = image.pixelColor(0, image.height() // 2).name()
            assert border.lower() == theme.colors()["accent"].lower(), f"the focused pane's border in {name}"
    finally:
        theme.apply(before)
