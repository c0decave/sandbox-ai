"""No QTimer.singleShot(ms, context, callable) in the app: widgets.single_shot(ms, context, callable) instead.

PySide6 6.12 keeps the callable of QTimer.singleShot(0, context, callable) for good when the context is deleted before
the call ran (Qt posts a 0 ms single shot to the context as a queued call; the posted call is dropped with its receiver,
the callable's reference is not): a bound method or a closure of a page then keeps the page, its window and all they
hold (CI of 0.2.83: every test of test_dialog_changes kept its window, ~30 MB; app part 2 grew to 4 GB and ran out of
its time). A timer of the context's own (widgets.single_shot) goes with the context, and its callable with it.
Measured with PySide6 6.12.0: 0 ms leaks with deleteLater and with shiboken6.delete, for a bound method and for a
lambda; 1, 50 and 60000 ms did not - the guard takes every delay, since the delay is often a name (LIST_WAIT,
late("...")) a test may set to 0."""
import ast
import gc
import pathlib
import weakref

import pytest

APP = pathlib.Path(__file__).resolve().parent.parent / "sandbox_ai_app"

# "module.py:function": why a QTimer.singleShot with a context must stay there (none so far)
ALLOWED = {}


def singles_with_context(source):
    """"function:line" of every QTimer.singleShot(ms, context, callable) of SOURCE (also a context given by name)."""
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "singleShot" \
                and (len(node.args) >= 3 or any(k.arg in ("context", "receiver") for k in node.keywords)):
            function = parents.get(node)
            while function is not None and not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                function = parents.get(function)
            found.append(f"{function.name if function else '<module>'}:{node.lineno}")
    return found


def test_the_guard_finds_what_it_is_for():
    assert singles_with_context("def f(self):\n    QTimer.singleShot(0, self, self.fit)\n") == ["f:2"]
    assert singles_with_context("def f(self):\n    QtCore.QTimer.singleShot(5, self, lambda: 1)\n") == ["f:2"]
    assert singles_with_context("QTimer.singleShot(0, context=w, functor=f)\n") == ["<module>:1"]
    assert not singles_with_context("def f(self):\n    QTimer.singleShot(0, self.fit)\n")
    assert not singles_with_context("def f(self):\n    widgets.single_shot(0, self, self.fit)\n")


def test_no_single_shot_of_the_app_has_a_context_that_could_keep_its_callable():
    found = [f"{path.name}:{where}" for path in sorted(APP.rglob("*.py"))
             for where in singles_with_context(path.read_text())]
    new = sorted(where for where in found if where.rsplit(":", 1)[0] not in ALLOWED)
    assert not new, ("QTimer.singleShot(ms, context, callable) keeps the callable for good when the context goes "
                     "first (PySide6): use widgets.single_shot(ms, context, callable), or name it in ALLOWED with "
                     f"why: {new}")
    stale = sorted(set(ALLOWED) - {where.rsplit(":", 1)[0] for where in found})
    assert not stale, f"no longer a QTimer.singleShot with a context: drop from ALLOWED: {stale}"


def module_names(source):
    """The names a module's own imports bind (at its top level)."""
    names = set()
    for node in ast.parse(source).body:
        if isinstance(node, ast.ImportFrom):
            names |= {alias.asname or alias.name for alias in node.names}
        elif isinstance(node, ast.Import):
            names |= {(alias.asname or alias.name).split(".")[0] for alias in node.names}
    return names


def test_every_module_that_calls_single_shot_has_it():
    """widgets.single_shot where the module imports widgets, single_shot where it imports that name (a part: its
    head's imports) - terminal.py called widgets.single_shot without widgets (a NameError when the app was activated
    again: the Board's restore tests found it)."""
    from backend_source import head_of
    missing = []
    for path in sorted(APP.glob("*.py")):
        source = path.read_text()
        head = head_of(path.name)
        if head == "widgets.py":
            continue  # (single_shot is defined in its namespace)
        names = module_names((APP / head).read_text())
        calls = [node.func for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)]
        if any(isinstance(f, ast.Attribute) and f.attr == "single_shot" and isinstance(f.value, ast.Name)
               and f.value.id == "widgets" for f in calls) and "widgets" not in names:
            missing.append(f"{path.name}: widgets.single_shot without widgets")
        if any(isinstance(f, ast.Name) and f.id == "single_shot" for f in calls) and "single_shot" not in names:
            missing.append(f"{path.name}: single_shot without importing it")
    assert not missing, missing


@pytest.mark.parametrize("delete", ["deleteLater", "shiboken"])
@pytest.mark.parametrize("ms", [0, 50])
def test_a_single_shot_whose_context_went_first_keeps_nothing(qapp, ms, delete):
    """widgets.single_shot: the context gone before the call ran - neither the context (a bound method of it) nor
    what a closure holds stays, and the call does not run."""
    import shiboken6
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication, QWidget
    from sandbox_ai_app import widgets

    class Page(QWidget):
        ran = []

        def call(self):
            Page.ran.append(self)

    class Held:
        pass

    page, held = Page(), Held()
    gone_page, gone_held = weakref.ref(page), weakref.ref(held)
    widgets.single_shot(ms, page, page.call)
    widgets.single_shot(ms, page, lambda h=held: Page.ran.append(h))
    if delete == "deleteLater":
        page.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    else:
        shiboken6.delete(page)
    del page, held
    for _ in range(5):
        qapp.processEvents()
    gc.collect()
    assert not Page.ran, "a single shot ran for a context that went"
    assert gone_page() is None, "the single shot kept its context"
    assert gone_held() is None, "the single shot kept what its callable holds"


@pytest.mark.parametrize("ms", [0, 30])
def test_a_single_shot_runs_once_and_leaves_nothing_behind(qapp, wait, ms):
    from PySide6.QtCore import QCoreApplication, QEvent, QObject
    from sandbox_ai_app import widgets
    context, ran = QObject(), []
    widgets.single_shot(ms, context, lambda: ran.append(1))
    assert wait(lambda: ran, 5)
    for _ in range(5):
        qapp.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert ran == [1]
    assert not context.children(), "the single shot stayed with its context"


@pytest.mark.parametrize("ms", [0, 30])
def test_a_single_shot_that_holds_the_last_reference_to_its_context_lets_go_of_it_safely(qapp, wait, ms):
    """test_ui_background crashed (a segmentation fault) with the first widgets.single_shot: a stopped command's
    SIGKILL timer held the command itself (its lambda), the command was nobody else's - the timer, deleted after it
    fired, let go of the lambda, the command went, and deleted its children: the timer being deleted. What ran is let go
    of in a later turn, outside the shot."""
    import gc
    import weakref
    from PySide6.QtCore import QCoreApplication, QEvent, QObject
    from sandbox_ai_app import widgets

    class Command(QObject):
        ran = []

        def kill(self):
            Command.ran.append(1)
    command = Command()
    gone = weakref.ref(command)
    widgets.single_shot(ms, command, lambda c=command: c.kill())
    del command  # (now only the single shot holds it)
    assert wait(lambda: Command.ran, 5)
    for _ in range(5):
        qapp.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
    assert gone() is None, "what ran was not let go of"


def test_a_single_shot_of_0_ms_runs_where_qts_own_would(qapp):
    """Where the app's code waited for its 0 ms single shots (the Board's start: the board of no folder shown again
    after the window's tab; its keyboard focus), they run as Qt's queued call did: with the posted events
    (sendPostedEvents runs them), in the order they were posted - a timer of 0 ms ran later (only in the event loop's
    timers) and the Board's restore tests failed."""
    from PySide6.QtCore import QCoreApplication, QObject, QTimer
    from sandbox_ai_app import widgets
    context, order = QObject(), []
    QTimer.singleShot(0, context, lambda: order.append("first"))
    widgets.single_shot(0, context, lambda: order.append("second"))
    QTimer.singleShot(0, context, lambda: order.append("third"))
    QCoreApplication.sendPostedEvents()
    assert order == ["first", "second", "third"]
