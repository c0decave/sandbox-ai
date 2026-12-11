"""Performance round 2 of 0.2.67 (the app's background work): commands the idle window no longer starts - counted, never
timed.

- What runs for the starts of the Sessions page (`sandbox-ai session parts`, and `dns-lists hits` after it): at most
  AT_ONCE reads open together (a page with twenty open starts started twenty processes at the same second), a read
  that found what the one before found is followed by a longer wait (FRESH, 2x, 3x), an action asks at once; the DNS
  blocklist hits are asked again only when there were some, the parts changed, or DNS_FRESH seconds passed.
- The update check (every hour: `sandbox-ai update mode --json`) is not started while its last answer said no check is
  due; the outdated check (every 30 minutes) is not started while the catalogs were read within 6 hours and no mode is
  auto.
- The app's heartbeat file is written in a thread, one write at a time.
"""
import threading

import pytest

from sandbox_ai_app import session_components as SC

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Page(SC.SessionComponents):
    """The Sessions page's part of it over a SandboxAI stand-in whose commands are counted; background() runs a read
    when asked to (finish), so a read can be open while others are asked."""

    def __init__(self, names, parts=None):
        self.instances = {n: SC.backend.Instance("session", f"session:{n}", n, run=f"claude-{n}", session=n,
                                                 state="running", agent="claude") for n in names}
        self.rows = {n: i for n, i in self.instances.items()}
        self.open_groups, self.starts_open = {}, True
        self.parts = parts if parts is not None else {}
        self.asked, self.hits_asked, self.open = [], [], []
        self.hits = {"summary": {"total": 0, "names": 0, "lists": [], "top": []}, "hits": []}
        self.sai = self
        self.shown = 0
        self.components_init()

    # -- SandboxAI --
    def session_parts(self, host, start):
        self.asked.append(start)
        return self.parts.get(start, {"parts": [], "components": []})

    def dns_hits(self, host, run):
        self.hits_asked.append(run)
        return self.hits

    def show_instances(self):
        self.shown += 1

    def isVisible(self):  # noqa: N802
        return True

    def finish(self):
        """Every read open ends (as the thread would): its done() runs, which may open the next reads."""
        while self.open:
            function, args, done = self.open.pop(0)
            try:
                result, error = function(*args), None
            except Exception as exc:  # noqa: BLE001
                result, error = None, exc
            done(result, error)
            self.read_components()


@pytest.fixture
def page(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(SC.time, "monotonic", clock)
    monkeypatch.setattr(SC, "on_screen", lambda widget: True)
    holder = {}

    def fake_background(function, *args, done, **kw):
        holder["page"].open.append((function, args, done))
    monkeypatch.setattr(SC, "background", fake_background)

    def make(names, **kw):
        made = Page(names, **kw)
        made.clock = clock
        holder["page"] = made
        return made
    return make


def test_no_more_than_a_few_reads_are_open_together(page):
    p = page([f"s{i}" for i in range(10)])
    p.read_components()
    assert len(p.open) == SC.AT_ONCE and len(p.components_reading) == SC.AT_ONCE
    p.read_components()  # (the next tick of the page: still the same ones open)
    assert len(p.open) == SC.AT_ONCE
    p.finish()  # (each end asks for the next)
    assert sorted(p.asked) == sorted(f"claude-s{i}" for i in range(10)) and len(p.asked) == 10


def test_a_read_that_found_the_same_is_followed_by_a_longer_wait(page):
    p = page(["a"])
    p.read_components()
    p.finish()
    assert p.asked == ["claude-a"]
    p.clock.now += SC.FRESH + 1  # (the first read found "something new": the next comes after FRESH)
    p.read_components()
    p.finish()
    assert len(p.asked) == 2
    p.clock.now += SC.FRESH + 1  # (the same twice: now FRESH is no longer enough)
    p.read_components()
    assert len(p.open) == 0 and len(p.asked) == 2
    p.clock.now += SC.FRESH
    p.read_components()
    p.finish()
    assert len(p.asked) == 3
    p.clock.now += SC.FRESH * SC.UNCHANGED_FACTOR - 1  # (never more than UNCHANGED_FACTOR x FRESH)
    p.read_components()
    assert not p.open
    p.clock.now += 2
    p.read_components()
    assert len(p.open) == 1


def test_a_change_or_an_action_is_read_at_once_again(page):
    p = page(["a"])
    p.read_components()
    p.finish()
    p.clock.now += SC.FRESH + 1
    p.read_components()
    p.finish()
    p.parts["claude-a"] = {"parts": [], "components": [{"kind": "tor", "name": "tor", "state": "running"}]}
    p.clock.now += SC.FRESH * 2 + 1
    p.read_components()
    p.finish()  # (found something else: the wait starts again)
    p.clock.now += SC.FRESH + 1
    p.read_components()
    assert len(p.open) == 1
    p.finish()
    p.read_components(force=True)  # (an action, Refresh: asks now, whatever the wait was)
    assert len(p.open) == 1


def test_the_dns_hits_are_not_asked_with_every_unchanged_read_of_a_start_without_any(page):
    p = page(["a"])
    p.read_components()
    p.finish()
    assert p.hits_asked == ["claude-a"]  # (the first time)
    for _ in range(3):
        p.clock.now += SC.FRESH * SC.UNCHANGED_FACTOR + 1
        p.read_components()
        p.finish()
    assert len(p.asked) == 4
    assert len(p.hits_asked) == 2  # not 4: the 2nd and the 4th read found nothing new, DNS_FRESH had not passed yet
    # (some were found: asked with every read; the parts of the start changing: asked too)
    p.hits = {"summary": {"total": 5, "names": 1, "lists": [{"list": "x", "name": "X", "category": "ads", "count": 5,
                                                              "names": 1}], "top": [{"host": "a.example", "count": 5}]},
              "hits": []}
    p.clock.now += SC.DNS_FRESH + 1
    p.read_components()
    p.finish()
    before = len(p.hits_asked)
    p.clock.now += SC.FRESH * SC.UNCHANGED_FACTOR + 1
    p.read_components()
    p.finish()
    assert len(p.hits_asked) == before + 1


# -- the window's timers --

@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from test_projects import make_window, close
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir(exist_ok=True)
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    w = make_window(monkeypatch)
    yield w
    close(w)


def test_the_hourly_update_question_is_not_asked_while_no_check_is_due(window, monkeypatch):
    asked = []
    monkeypatch.setattr(window.sai, "has_update_mode", lambda: True)
    monkeypatch.setattr("sandbox_ai_app.ui.background", lambda function, *a, **k: asked.append(function)
                        if function == window.sai.update_status else None)  # (the malicious packages' refresh is another call)
    day = 1_800_000_000
    window.update_clock = lambda: day + 3600
    data = {"mode": "notify", "last_check": day, "result": {}}
    window.start_update_check()
    assert len(asked) == 1  # (nothing known yet)
    window.update_mode_read(data, None)
    for hour in range(2, 20):
        window.update_clock = lambda hour=hour: day + 3600 * hour
        window.start_update_check()
    assert len(asked) == 1, "nothing asked while the day's check is not due"
    window.update_clock = lambda: day + 86400 + 1
    window.start_update_check()
    assert len(asked) == 2


def test_the_outdated_check_is_not_started_while_the_catalogs_are_fresh_and_no_mode_is_auto(window, monkeypatch):
    asked = []
    monkeypatch.setattr(window.sai, "has_outdated", lambda: True, raising=False)
    monkeypatch.setattr("sandbox_ai_app.ui.background", lambda function, *a, **k: asked.append(function))
    from sandbox_ai_app import backend
    now = 1_800_000_000
    window.update_clock = lambda: now
    data = backend.outdated_data({"items": [], "read": now - 60, "modes": {"mcp": "notify", "toolchain": "ask"}})
    window.start_outdated_check()
    assert len(asked) == 1
    window.outdated_checked(data, None)
    assert window.outdated_running is False
    for minutes in range(30, 330, 30):
        window.update_clock = lambda minutes=minutes: now + minutes * 60
        window.start_outdated_check()
    assert len(asked) == 1
    window.update_clock = lambda: now - 60 + 6 * 3600 + 1
    window.start_outdated_check()
    assert len(asked) == 2
    window.outdated_running = False
    # a mode auto takes updates in its window: asked every time
    auto = backend.outdated_data({"items": [], "read": now, "modes": {"mcp": "auto"}})
    window.outdated_checked(auto, None)
    window.update_clock = lambda: now + 600
    window.start_outdated_check()
    assert len(asked) == 3


def test_the_heartbeat_timer_writes_in_a_thread_one_at_a_time(window, monkeypatch):
    threads, release = [], threading.Event()

    def beat(on=True):
        threads.append(threading.current_thread())
        release.wait(5)
        return True
    monkeypatch.setattr(window.sai, "watcher_heartbeat", beat)
    window.heartbeat_timer.start()
    window.beat()
    window.beat()  # (a write runs: no second)
    release.set()
    deadline = threading.Event()
    for _ in range(100):
        QtWidgets.QApplication.processEvents()
        if window.heartbeat_on:
            break
        deadline.wait(0.05)
    assert window.heartbeat_on and len(threads) == 1 and threads[0] is not threading.main_thread()
    window.heartbeat_timer.stop()


def test_the_daily_refresh_of_the_malicious_packages_is_asked_when_the_update_mode_is_read(window, monkeypatch):
    """An app used without a terminal and without the update timer (the AppImage, the macOS app) runs
    `sandbox-ai packages update --if-due` itself: nothing when it is not due, at most once an hour."""
    asked = []
    monkeypatch.setattr("sandbox_ai_app.ui.background", lambda function, *a, **k: asked.append((function, a, k)))
    day = 1_800_000_000
    window.update_clock = lambda: day
    data = {"mode": "off", "last_check": None, "result": {}}
    window.update_mode_read(data, None)
    window.update_mode_read(data, None)
    packages = [(f, a) for f, a, k in asked if a[:2] == ("packages", "update")]
    assert len(packages) == 1 and packages[0][1] == ("packages", "update", "--if-due")
    assert packages[0][0] == window.sai.call, "mode off too: it follows packages_sync, not the update mode"
    window.update_clock = lambda: day + 3601
    window.update_mode_read(data, None)
    assert len([1 for f, a, k in asked if a[:2] == ("packages", "update")]) == 2
    window.update_mode_read(None, ValueError("unreadable"))  # (nothing asked for an unreadable answer)
    assert len([1 for f, a, k in asked if a[:2] == ("packages", "update")]) == 2

