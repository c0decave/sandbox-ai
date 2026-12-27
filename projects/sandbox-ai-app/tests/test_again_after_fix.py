"""Live audit 2026-12-25, R12: the fix is done, the action is not continued ("The new host key of mac is trusted: do
it again."). What led to a warning is known centrally (again.py): the background call whose result is being handled,
the slot of a widgets.button or a context menu's entry, the button whose click is delivered to the page - and
widgets.warn hands it to the fix that takes the warning's place."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QPushButton, QWidget  # noqa: E402

from sandbox_ai_app import again, ssh_offer, unlock_offer, update_offer, widgets  # noqa: E402


def spin(until, limit=5000):
    loop = QEventLoop()
    timer = QTimer()
    timer.timeout.connect(lambda: loop.quit() if until() else None)
    timer.start(10)
    QTimer.singleShot(limit, loop.quit)
    loop.exec()
    timer.stop()
    assert until()


@pytest.fixture
def fixes(monkeypatch):
    """The three hooks of a warning, recorded: [(kind, text, then)] - each takes the warning's place for its words."""
    met = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)

    def hook(kind, word):
        def at_once(parent, text, then=None, *rest, **more):
            if word in text:
                met.append((kind, text, then))
                return True
            return False
        return at_once
    monkeypatch.setattr(widgets, "unlock_at_once", hook("unlock", "secrets are locked"))
    monkeypatch.setattr(widgets, "ssh_at_once", hook("ssh", "host key"))
    return met


def test_the_background_call_that_failed_runs_again_with_the_same_done(qapp, fixes):
    calls, results = [], []

    def read(host):
        calls.append(host)
        if len(calls) == 1:
            raise RuntimeError("the SSH host key of mac changed")
        return "kits of " + host

    def done(result, error):
        if error is not None:
            widgets.warn(None, "Kits", f"Cannot list the kits: {error}")
        else:
            results.append(result)
    widgets.background(read, "mac", done=done)
    spin(lambda: fixes)
    kind, _, then = fixes[0]
    assert kind == "ssh" and callable(then) and calls == ["mac"]
    then()  # (the fix is done)
    spin(lambda: results)
    assert calls == ["mac", "mac"] and results == ["kits of mac"]


def test_a_call_that_succeeded_is_not_run_again_and_a_timers_warning_has_nothing(qapp, fixes):
    widgets.background(lambda: "built", done=lambda result, error: widgets.warn(None, "Start", "the secrets are locked"))
    spin(lambda: fixes)
    assert fixes[0][2] is None  # the build is not what failed: nothing known to run again
    widgets.warn(None, "Read", "the secrets are locked")
    assert fixes[1][2] is None
    assert again.STACK == []


def test_an_explicit_continuation_wins(qapp, fixes):
    mine = lambda: None  # noqa: E731
    with again.acting(lambda: 1 / 0):
        widgets.warn(None, "x", "the secrets are locked", unlock=mine)
    assert fixes[0][2] is mine


def test_the_slot_of_a_button_runs_again_also_from_the_calls_it_started(qapp, fixes):
    runs = []

    def start():
        runs.append("start")
        widgets.background(lambda: "plan", done=lambda result, error: widgets.warn(None, "Start", "the secrets are locked"))
    button = widgets.button("Start", "Starts it", start)
    button.click()
    spin(lambda: fixes)
    assert callable(fixes[0][2])
    fixes[0][2]()
    assert runs == ["start", "start"]
    spin(lambda: len(fixes) == 2)

    def sync():
        runs.append("sync")
        widgets.warn(None, "Dry run", "the SSH host key of mac changed")
    widgets.button("Dry run", "Checks it", sync).click()
    fixes[-1][2]()
    assert runs[-2:] == ["sync", "sync"]


def test_a_context_menu_entry_runs_again(qapp, fixes):
    page, runs = QWidget(), []

    def stop():
        runs.append("stop")
        widgets.warn(page, "Stop", "the secrets are locked")
    menu = widgets.context_menu(page, [("Stop", True, "", stop)])
    menu.actions()[0].trigger()
    fixes[0][2]()
    assert runs == ["stop", "stop"]


def test_the_button_whose_click_reaches_a_method_of_the_page_is_clicked_again(qapp, fixes):
    class Page(QWidget):
        def __init__(self):
            super().__init__()
            self.runs = 0
            self.go = QPushButton("Go", self)
            self.go.clicked.connect(self.dry_run)
            self.toggle = QPushButton("Keep", self)
            self.toggle.setCheckable(True)
            self.toggle.clicked.connect(self.dry_run)

        def dry_run(self, *_):
            self.runs += 1
            widgets.warn(self, "Dry run", "the SSH host key of mac changed")
    page = Page()
    page.go.click()
    assert page.runs == 1 and callable(fixes[0][2])
    fixes[0][2]()
    assert page.runs == 2
    page.toggle.click()
    assert fixes[-1][2] is None  # a second click would undo a toggle
    widgets.warn(page, "Later", "the SSH host key of mac changed")
    assert fixes[-1][2] is None  # no click is being delivered now


def test_run_each_runs_only_what_failed_again(qapp, fixes):
    calls, seen = [], []

    def stop(name):
        calls.append(name)
        if name == "b" and calls.count("b") == 1:
            return 1, "", "the secrets are locked"
        return 0, "", ""

    def done(outcomes):
        seen.append([item for item, _, _ in outcomes])
        bad = widgets.failed(outcomes)
        if bad:
            widgets.warn(None, "Stop", bad[0][1])
    widgets.run_each(stop, ["a", "b", "c"], done=done)
    spin(lambda: fixes)
    fixes[0][2]()
    spin(lambda: len(seen) == 2)
    assert calls == ["a", "b", "c", "b"] and seen == [["a", "b", "c"], ["b"]]


def test_no_fix_says_do_it_again(qapp, monkeypatch):
    """Without anything to run again the fix is said as done - never an instruction."""
    import inspect
    for module in (ssh_offer, unlock_offer, update_offer):
        assert "do it again" not in inspect.getsource(module).split('"""', 2)[2]
