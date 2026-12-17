"""Dropdowns that list sessions, sandboxes or runs (0.2.83; user 2026-12-16: "active sessions always on top, ordered by
letter, stopped sessions below with a separator line"): one helper, widgets.fill_session_combo - what runs or is paused
first, A-Z without regard to case, a separator line (insertSeparator), the stopped ones A-Z; the choice kept by its
data. A guard finds a combo that lists sessions without it."""
import ast
import pathlib
import re

import pytest
from backend_source import files_of, head_of

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QComboBox  # noqa: E402

from sandbox_ai_app import widgets  # noqa: E402

PACKAGE = pathlib.Path(__file__).resolve().parent.parent / "sandbox_ai_app"


def shown(combo):
    return ["|" if widgets.is_separator(combo, i) else combo.itemText(i) for i in range(combo.count())]


def test_running_first_a_to_z_a_separator_the_stopped_a_to_z(qapp):
    combo = QComboBox()
    widgets.fill_session_combo(combo, [("zeta", "z", False), ("Beta", "b", True), ("alpha", "a", False),
                                       ("delta", "d", True), ("Alpha2", "a2", True), ("Gamma", "g", False)])
    assert shown(combo) == ["Alpha2", "Beta", "delta", "|", "alpha", "Gamma", "zeta"]
    assert [combo.itemData(i) for i in range(combo.count()) if not widgets.is_separator(combo, i)] == \
        ["a2", "b", "d", "a", "g", "z"]
    assert widgets.is_separator(combo, 3) and not widgets.is_separator(combo, 0)


def test_a_folder_comes_after_the_stopped_ones_without_a_line_of_its_own(qapp):
    combo = QComboBox()
    widgets.fill_session_combo(combo, [("Folder: /x", "f", None), ("old", "o", False), ("busy", "b", True)])
    assert shown(combo) == ["busy", "|", "old", "Folder: /x"]
    widgets.fill_session_combo(combo, [("Folder: /x", "f", None), ("busy", "b", True)])
    assert shown(combo) == ["busy", "Folder: /x"]


def test_the_name_sorts_not_the_longer_title(qapp):
    combo = QComboBox()
    widgets.fill_session_combo(combo, [("Session: b (running)", "b", True, "b"), ("Running: a1 (/srv)", "a", True, "a1")])
    assert shown(combo) == ["Running: a1 (/srv)", "Session: b (running)"]


def test_no_separator_when_one_group_is_empty(qapp):
    combo = QComboBox()
    widgets.fill_session_combo(combo, [("b", 1, True), ("a", 2, True)])
    assert shown(combo) == ["a", "b"]
    widgets.fill_session_combo(combo, [("b", 1, False), ("a", 2, False)])
    assert shown(combo) == ["a", "b"]
    widgets.fill_session_combo(combo, [])
    assert combo.count() == 0


def test_first_and_last_items_stay_where_they_are(qapp):
    combo = QComboBox()
    widgets.fill_session_combo(combo, [("b", "b", True), ("a", "a", False)], first=[("All", None)],
                               last=[("Everything", "all")])
    assert shown(combo) == ["All", "b", "|", "a", "Everything"]


def test_the_choice_is_kept_by_its_data_not_by_its_index(qapp):
    combo = QComboBox()
    widgets.fill_session_combo(combo, [("b", "b", True), ("c", "c", False)])
    combo.setCurrentIndex(combo.findData("c"))
    # the list changes under it: a new one runs first, "c" moves down and "b" has stopped
    widgets.fill_session_combo(combo, [("a", "a", True), ("c", "c", True), ("b", "b", False)])
    assert combo.currentData() == "c" and combo.currentText() == "c"
    widgets.fill_session_combo(combo, [("a", "a", True)])  # no longer listed: the first, never a separator
    assert combo.currentData() == "a"
    widgets.fill_session_combo(combo, [("a", "a", True), ("b", "b", False)], current="b")
    assert combo.currentData() == "b"
    assert not widgets.is_separator(combo, combo.currentIndex())


def test_no_signal_while_it_fills_and_the_separator_cannot_be_chosen(qapp):
    combo = QComboBox()
    seen = []
    combo.currentIndexChanged.connect(seen.append)
    combo.activated.connect(seen.append)
    widgets.fill_session_combo(combo, [("b", "b", True), ("a", "a", False)])
    assert seen == []
    separator = next(i for i in range(combo.count()) if widgets.is_separator(combo, i))
    flags = combo.model().flags(combo.model().index(separator, 0))
    assert not flags & QtWidgets.QComboBox().model().flags(combo.model().index(0, 0)).__class__(0x20)  # (not enabled)
    assert widgets.chosen_index(combo, None) == 0 and widgets.chosen_index(combo, "gone") == 0
    only_stopped = QComboBox()
    only_stopped.addItem("x", None)
    only_stopped.insertSeparator(1)
    only_stopped.addItem("y", "y")
    assert widgets.chosen_index(only_stopped, "y") == 2


# -- the guard: a combo that lists sessions is filled with the helper --

SESSIONS = re.compile(r"\b(instances?|sessions?|sandboxes|starts?|runs?|targets)\b|\.get\('(agent|state)'\)|\.state\b|\['agent'\]")
FILL = ("fill_session_combo", "session_order")
# (file, function): a combo that fills from sessions or runs without the helper, and why it is none of its business.
ALLOWED = {
    ("board_view.py", "login_rows"): "the agent logins of this host (one per account), not sandboxes",
    ("board_view.py", "fill_mcp_combo"): "MCP server names (the catalog's are 'added at the start'), not starts",
    ("notify_view.py", "__init__"): "the notification levels, one of them named for what 'starts'",
    ("settings.py", "__init__"): "a setting's choices ('session' is one of them), not sessions",
}


ADDERS = ("addItem", "addItems", "insertItem", "insertItems")
LOOPS = (ast.For, ast.AsyncFor, ast.While, ast.comprehension)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)


def combo_fills(source):
    """[(line, function, header)] of the addItem/addItems/insertItem calls (also named, as in `map(box.addItem, sessions)`)
    that fill a combo in a loop over sessions, sandboxes, runs, starts or targets - a `for`, a `while`, a comprehension or
    generator (also inside the call's own arguments: addItems([s.name for s in sessions])), or map() - in a function that
    does not use the helper. A loop's header, its target or its test names what it runs over."""
    tree = ast.parse(source)
    lines = source.splitlines()
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Attribute) and node.attr in ADDERS):
            continue
        call = parents.get(node)
        call = call if isinstance(call, ast.Call) and call.func is node else node  # (the call, or the bare name given to map)
        contexts = []  # (text that says what it runs over, the line that says it)
        if isinstance(call, ast.Call) and any(isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp))
                                              for arg in call.args for n in ast.walk(arg)):
            contexts.append((ast.unparse(call), lines[call.lineno - 1].strip()))  # (addItems([... for s in sessions]))
        header, function, parent = None, None, call
        while parent in parents:
            parent = parents[parent]
            if isinstance(parent, COMPREHENSIONS):  # (the call is its element: its loops are the generators')
                for generator in parent.generators:
                    contexts.append((ast.unparse(generator.iter) + " " + ast.unparse(generator.target) + " " + ast.unparse(call),
                                    lines[generator.iter.lineno - 1].strip()))
            elif isinstance(parent, LOOPS):
                if isinstance(parent, ast.comprehension):
                    text, line = ast.unparse(parent.iter) + " " + ast.unparse(parent.target), lines[parent.iter.lineno - 1].strip()
                elif isinstance(parent, ast.While):
                    text, line = ast.unparse(parent.test), lines[parent.lineno - 1].strip()
                else:
                    text, line = ast.unparse(parent.iter) + " " + ast.unparse(parent.target), lines[parent.lineno - 1].strip()
                contexts.append((text + " " + ast.unparse(call), line))
            elif isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and parent.func.id == "map":
                contexts.append((ast.unparse(parent), lines[parent.lineno - 1].strip()))
            if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
                function = parent
                break
        header = next((line for text, line in contexts if SESSIONS.search(text)), None)
        if header is not None and function is not None and not any(
                isinstance(n, ast.Attribute) and n.attr in FILL or isinstance(n, ast.Name) and n.id in FILL
                for n in ast.walk(function)):
            found.append((call.lineno, function.name, header))
    return found


def test_the_finder_finds_a_loop_over_sessions_without_the_helper():
    bad = "def f(self):\n    for session in sessions:\n        self.box.addItem(session.name)\n"
    assert combo_fills(bad) == [(3, "f", "for session in sessions:")]
    good = "def f(self):\n    widgets.fill_session_combo(self.box, [(s.name, s.name, s.up) for s in sessions])\n"
    assert combo_fills(good) == []
    assert combo_fills("def f(self):\n    for host in hosts:\n        self.box.addItem(host)\n") == []
    # (review 0.2.83: other ways to fill a combo from sessions)
    for source, header in (
            ("def f(self):\n    self.box.addItems([s.name for s in sessions])\n", "self.box.addItems([s.name for s in sessions])"),
            ("def f(self):\n    [self.box.addItem(r.name) for r in runs]\n", "[self.box.addItem(r.name) for r in runs]"),
            ("def f(self):\n    list(map(self.box.addItem, sandboxes))\n", "list(map(self.box.addItem, sandboxes))"),
            ("def f(self):\n    for r in self.runs():\n        if r.up:\n            self.box.insertItem(0, r.name)\n",
             "for r in self.runs():"),
            ("def f(self):\n    while starts:\n        self.box.addItem(starts.pop())\n",
             "while starts:"),
            ("def f(self):\n    self.box.addItems(name for name in (s.name for s in instances))\n",
             "self.box.addItems(name for name in (s.name for s in instances))"),
            ("def f(self):\n    for host in hosts:\n        for s in sessions:\n            self.box.addItem(s.name)\n",
             "for s in sessions:")):
        assert [h for _l, _f, h in combo_fills(source)] == [header], source
    # (a helper in the function ends the finding; so does a function that fills it from something else)
    assert combo_fills("def f(self):\n    widgets.fill_session_combo(self.a, x)\n    self.b.addItems([s.name for s in sessions])\n") == []
    assert combo_fills("def f(self):\n    self.box.addItems([h.name for h in hosts])\n    self.box.addItem('x')\n") == []


def test_every_combo_of_sessions_uses_the_helper():
    found = []
    for path in sorted(PACKAGE.glob("*.py")):
        for line, function, header in combo_fills(path.read_text(encoding="utf-8")):
            if (head_of(path.name), function) not in ALLOWED:
                found.append(f"{path.name}:{line} {function}: {header}")
    assert not found, "fill it with widgets.fill_session_combo:\n" + "\n".join(found)


def test_what_the_guard_lets_through_is_still_there():
    """An entry of ALLOWED whose function does not fill a combo from sessions any more is removed from it."""
    for (name, function), reason in ALLOWED.items():
        if reason is None:
            continue
        hits = [f for path in files_of(name) for _line, f, _h in combo_fills(path.read_text(encoding="utf-8"))]
        assert function in hits, (name, function)


def test_the_file_managers_sandbox_folders_run_first_a_to_z_a_line_the_kept_ones_then_other_folders():
    from sandbox_ai_app import files_page
    roots = [("project", "p", "/proj"), ("session-home", "Zed", "/s/zed/home"), ("run", "bravo", "/w/bravo"),
             ("session", "alpha", "/w/alpha"), ("session-home", "alpha", "/s/alpha/home"), ("run", "Zed", "/w/zed"),
             ("run-home", "bravo", "/s/bravo"), ("started-in", "x", "/here")]
    found = files_page.with_lines(roots, lambda kind, label, path: (f"{kind}:{label}", path, None, True))
    assert [None if item is None else item[0] for item in found] == [
        "run:bravo", "run-home:bravo", "session-home:Zed", "run:Zed", None,  # (Zed runs: its session's HOME with it)
        "session:alpha", "session-home:alpha", None, "project:p", "started-in:x"]
    assert files_page.with_lines([("session", "a", "/a")], lambda *r: ("a", r[2], None, True)) == [("a", "/a", None, True)]
    assert files_page.with_lines([], lambda *r: r) == []
