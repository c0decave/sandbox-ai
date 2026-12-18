"""No widget is shown before it has a parent: a widget without a parent made visible is a window of its own for a
moment (a flash; on a tiling window manager every other window is laid out anew around it - the app flickered at its
start and with every notification). A static check over the app's code: in one function, a widget made there and
shown (setVisible with anything but False, show(), setRowVisible) before the line that puts it into a layout."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "sandbox_ai_app"
ADD = {"addWidget", "addRow", "insertWidget", "setWidget", "addTab", "insertRow", "setCellWidget", "setCornerWidget",
       "addPermanentWidget"}
SHOW = {"setVisible", "show", "setRowVisible"}


def name_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
        return "self." + node.attr
    return None


def hidden(call):
    return call.func.attr == "setVisible" and call.args and isinstance(call.args[0], ast.Constant) \
        and call.args[0].value is False


def shown_early(source):
    found = []
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, ast.FunctionDef):
            continue
        made, shown, added = {}, {}, {}
        for node in ast.walk(function):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                call = node.value
                parentless = not any(k.arg == "parent" for k in call.keywords) and (
                    not call.args or (len(call.args) == 1 and isinstance(call.args[0], (ast.Constant, ast.JoinedStr,
                                                                                         ast.Call))))
                for target in node.targets:
                    name = name_of(target)
                    if name and parentless:
                        made.setdefault(name, node.lineno)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in SHOW and not hidden(node):
                    name = name_of(node.args[0]) if node.func.attr == "setRowVisible" and node.args \
                        else name_of(node.func.value)
                    if name:
                        shown.setdefault(name, node.lineno)
                if node.func.attr in ADD:
                    for argument in node.args:
                        name = name_of(argument)
                        if name:
                            added[name] = max(added.get(name, 0), node.lineno)
        found += [f"{function.name}: {name} shown at line {line}, put in its place at {added[name]}"
                  for name, line in shown.items() if name in made and name in added and made[name] < line < added[name]]
    return found


def test_the_check_finds_a_widget_shown_before_it_has_a_parent():
    assert shown_early("def f(self):\n    x = QLabel('a')\n    x.setVisible(True)\n    layout.addWidget(x)\n")
    assert not shown_early("def f(self):\n    x = QLabel('a')\n    x.setVisible(False)\n    layout.addWidget(x)\n")
    assert not shown_early("def f(self):\n    x = QLabel('a')\n    layout.addWidget(x)\n    x.setVisible(True)\n")


def test_no_widget_of_the_app_is_shown_before_it_has_a_parent():
    problems = [f"{path.name}: {problem}" for path in sorted(APP.glob("*.py"))
                for problem in shown_early(path.read_text())]
    assert not problems, "\n".join(problems)


# -- the rules of flicker review 3 (2026-12-10: a code audit of every call that can move, resize, show, hide or lay out
# a window again). Static, over the app's code: a call that is fine where it is made, and a flicker when a timer or an
# answer repeats it, must be one of the few reviewed ones named here (with why), so that the next one is looked at.

def parent_links(tree):
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            child.parent = node


def enclosing_function(node):
    while hasattr(node, "parent"):
        node = node.parent
        if isinstance(node, ast.FunctionDef):
            return node


# Where a widget is made, its sheet is set once: the constructors and the helpers that build one; set_sheet compares;
# mark_drop changes it only when the drop target changes (a property check before it).
MADE_AT_CONSTRUCTION = {"__init__", "set_sheet", "wrapping_text", "section_heading", "steady_room", "mark_drop"}


def unguarded_style_sheets(source):
    """setStyleSheet calls on a widget that are none of: where a widget is made (MADE_AT_CONSTRUCTION), through
    widgets.set_sheet (it compares), under an `if` that compares the sheet that is there (styleSheet()), on the
    application (app: a theme change)."""
    tree = ast.parse(source)
    parent_links(tree)
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "setStyleSheet"):
            continue
        if isinstance(node.func.value, ast.Name) and node.func.value.id == "app":
            continue
        function = enclosing_function(node)
        if function is not None and function.name in MADE_AT_CONSTRUCTION:
            continue
        guarded, up = False, node
        while hasattr(up, "parent") and not isinstance(up, ast.FunctionDef):
            up = up.parent
            if isinstance(up, ast.If) and "styleSheet" in ast.unparse(up.test):
                guarded = True
        if not guarded:
            found.append(f"{function.name if function else '<module>'}:{node.lineno}")
    return found


# Timer callbacks (QTimer.timeout, singleShot) that call, directly or through one method of the class, what changes a
# window's or a widget's place, size, hints or sheet - each looked at (flicker review 3) and found to do nothing when
# nothing changed, or to be a one-off:
REVIEWED_TIMER_CALLS = {
    "BoardPage.inspect": "builds the rows of one part's properties (setMaximumHeight on a new row's field), once per selection",
    "DockFold.apply": "setMaximumSize of a panel: Qt does nothing for the size it has; guarded against re-entry (applying)",
    "FloatPlacement.place": "setGeometry only `if placed != dock.geometry()`",
    "Toast.restyle": "setStyleSheet only `if self.styleSheet() != sheet`",
    "Spotlight.place": "setGeometry/raise_ of the tour's frame, once per step (tests/test_flicker_fixes.py)",
    "MainWindow.fit_nav_width": "setFixedWidth of the navigation: the width its titles need, the same until the theme or language changes",
    "FileDock.undock": "a file out of its tab into a window, once per double click on the tab; only `if e.docked`",
}
WINDOW_CALLS = {"setWindowFlags", "setWindowFlag", "setWindowState", "setParent", "adjustSize", "resize", "move",
                "setGeometry", "setMinimumSize", "setMinimumWidth", "setMinimumHeight", "setMaximumSize",
                "setMaximumWidth", "setMaximumHeight", "setFixedSize", "setFixedWidth", "setFixedHeight", "raise_",
                "activateWindow", "showNormal", "showMaximized", "showMinimized", "createWinId", "winId", "setStyleSheet"}


def self_method(node):
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
        return node.attr


def classes_of(source):
    return [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ClassDef)]


def app_classes():
    """Every class of the app's modules. MainWindow and SandboxesPage are in several modules (ui_window*.py,
    ui_sessions*.py: the class and its *Mixin bases): each is one class again here, as its callbacks and its timers
    are one class at run time."""
    classes = [cls for path in sorted(APP.glob("*.py")) for cls in classes_of(path.read_text())]
    mixins = {cls.name: cls for cls in classes if cls.name.endswith("Mixin")}
    whole = []
    for cls in classes:
        if cls.name in mixins:
            continue
        bases = [ast.unparse(base) for base in cls.bases if ast.unparse(base) in mixins]
        if bases:
            cls = ast.ClassDef(name=cls.name, bases=cls.bases, keywords=[], decorator_list=[],
                               body=[*cls.body, *(item for base in bases for item in mixins[base].body)])
        whole.append(cls)
    return whole


def timer_callbacks_that_change_windows(source):
    """"Class.method" of every timer callback (connected to a timeout, the target of QTimer.singleShot or of
    widgets.single_shot) that calls one of WINDOW_CALLS itself or through one method of its class. SOURCE: a module's
    text, or the classes."""
    found = []
    for cls in (classes_of(source) if isinstance(source, str) else source):
        methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
        callbacks = set()
        for method in methods.values():
            for node in ast.walk(method):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "single_shot":
                    targets = node.args[2:]  # widgets.single_shot(ms, context, callable), called by its bare name
                elif not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                    continue
                elif node.func.attr == "connect" and isinstance(node.func.value, ast.Attribute) \
                        and node.func.value.attr == "timeout":
                    targets = node.args[:1]
                elif node.func.attr == "singleShot" and len(node.args) >= 2:
                    targets = node.args[1:]
                elif node.func.attr == "single_shot" and len(node.args) >= 3:
                    targets = node.args[2:]  # widgets.single_shot(ms, context, callable)
                else:
                    continue
                for target in targets:
                    for part in ast.walk(target):
                        if self_method(part) in methods:
                            callbacks.add(self_method(part))
        for name in sorted(callbacks):
            seen, todo, hit = set(), [(name, 0)], False
            while todo and not hit:
                current, depth = todo.pop()
                if current in seen or current not in methods:
                    continue
                seen.add(current)
                for node in ast.walk(methods[current]):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                        hit = hit or node.func.attr in WINDOW_CALLS
                        if self_method(node.func) and depth < 1:
                            todo.append((self_method(node.func), depth + 1))
            if hit:
                found.append(f"{cls.name}.{name}")
    return found


def test_the_checks_of_the_audit_find_what_they_are_for():
    assert unguarded_style_sheets("def f(w, c):\n    w.setStyleSheet('x')\n")
    assert not unguarded_style_sheets("def f(w, c):\n    if w.styleSheet() != c:\n        w.setStyleSheet(c)\n")
    assert not unguarded_style_sheets("class A:\n    def __init__(self):\n        self.setStyleSheet('x')\n")
    assert not unguarded_style_sheets("def f(app):\n    app.setStyleSheet('x')\n")
    timer = ("class A:\n    def start(self):\n        self.t.timeout.connect(self.tick)\n"
             "    def tick(self):\n        self.look()\n    def look(self):\n        self.window().resize(1, 2)\n")
    assert timer_callbacks_that_change_windows(timer) == ["A.tick"]
    for shot in ("widgets.single_shot(0, self, self.tick)", "single_shot(0, self, self.tick)"):
        assert timer_callbacks_that_change_windows(timer.replace("self.t.timeout.connect(self.tick)", shot)) == ["A.tick"]
    assert not timer_callbacks_that_change_windows(timer.replace("resize(1, 2)", "update()"))


def test_no_style_sheet_is_set_again_and_again():
    """setStyleSheet styles the widget and everything in it anew, and asks for their layout, also for the sheet it has:
    through widgets.set_sheet, or under a comparison with styleSheet(), or where the widget is made."""
    problems = [f"{path.name}: {problem}" for path in sorted(APP.glob("*.py"))
                for problem in unguarded_style_sheets(path.read_text())]
    assert not problems, "\n".join(problems)


def test_a_timer_callback_that_changes_a_window_is_one_that_was_looked_at():
    found = set(timer_callbacks_that_change_windows(app_classes()))
    new = sorted(found - set(REVIEWED_TIMER_CALLS))
    assert not new, ("a timer callback that moves, sizes, restyles, reparents or raises something: is it a no-op when "
                     "nothing changed, and can it feed back into its own layout? Review it, then name it in "
                     f"REVIEWED_TIMER_CALLS: {new}")
    gone = sorted(set(REVIEWED_TIMER_CALLS) - found)
    assert not gone, f"reviewed, and no longer a timer callback that changes a window: drop from the list: {gone}"


# A window's least or fixed size is told to the window system (WM_NORMAL_HINTS); a tiling window manager keeps to it and
# never makes the window smaller again. So a window (a class of QDialog, QMainWindow, QWizard or a *Window / *Dialog)
# sets it where it is made (__init__), never in a method that runs again - but these, the dialogs that fit their size to
# what they show once (tests/test_dialog_changes.py and test_dialog_wm_fight.py measure each of them under a stand-in of
# the window manager):
REVIEWED_WINDOW_MINIMUMS = {
    "GiveDialog.reserve_room": "the room the dialog needs for its longest row, once, as it is opened (credentials_page)",
    "SettingsDialog.fit": "the tab titles' width and the screen's height, once, as the dialog is made (settings)",
    "EditorWindow.set_docked": "no least size while a file is in its tab (a child then, no window: nothing told), its "
                               "own back as it leaves the tab - after setParent, before it is shown (file_dock.undock)",
}
HINT_SETTERS = {"setMinimumSize", "setMinimumWidth", "setMinimumHeight", "setMaximumSize", "setMaximumWidth",
                "setMaximumHeight", "setFixedSize", "setFixedWidth", "setFixedHeight"}


def window_hints_set_later(source):
    found = []
    for cls in (classes_of(source) if isinstance(source, str) else source):
        bases = [ast.unparse(base) for base in cls.bases]
        if not (any(kind in base for base in bases for kind in ("QDialog", "QMainWindow", "QWizard", "QMessageBox"))
                or cls.name.endswith(("Window", "Dialog"))):
            continue
        for method in (n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name != "__init__"):
            for node in ast.walk(method):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                        and node.func.attr in HINT_SETTERS and ast.unparse(node.func.value) == "self":
                    found.append(f"{cls.name}.{method.name}")
    return sorted(set(found))


def test_a_window_sets_its_least_size_where_it_is_made():
    assert window_hints_set_later("class A(QDialog):\n    def go(self):\n        self.setMinimumSize(1, 2)\n") == ["A.go"]
    assert not window_hints_set_later("class A(QDialog):\n    def __init__(self):\n        self.setMinimumSize(1, 2)\n")
    assert not window_hints_set_later("class A(QWidget):\n    def go(self):\n        self.setMinimumSize(1, 2)\n")
    found = set(window_hints_set_later(app_classes()))
    new = sorted(found - set(REVIEWED_WINDOW_MINIMUMS))
    assert not new, f"a window changes its least or fixed size after it is made (the window manager is told): {new}"
    gone = sorted(set(REVIEWED_WINDOW_MINIMUMS) - found)
    assert not gone, f"no longer so: drop from REVIEWED_WINDOW_MINIMUMS: {gone}"
