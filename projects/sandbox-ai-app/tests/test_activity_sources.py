"""The Activity page's source picker: what runs first, a line, then what has stopped; the runs and sessions the
Canaries tab lists are offered too (stopped runs, runs of sessions gone); the same rule in every picker that mixes
running and stopped starts (the Traffic page, the Logs page of another host, the Canaries tab's run box)."""
import types

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from sandbox_ai_app import activity_page, backend, canaries_view, i18n, widgets  # noqa: E402

DIVIDER = "|"  # (a separator line of the combo: widgets.fill_session_combo's insertSeparator)


def items(combo):
    return [DIVIDER if widgets.is_separator(combo, i) else combo.itemText(i) for i in range(combo.count())]


def instance(kind, name, state, project="/srv/app"):
    return backend.Instance(kind, f"h:{name}", name, project=project, state=state)


class FakeSai:
    """What read_sources asks of the backend."""
    directory = "."

    def __init__(self, runs=None, sessions=(), logs=(), canary=()):
        self._runs, self._sessions, self._logs, self._canary = runs or {}, list(sessions), list(logs), \
            canary if isinstance(canary, Exception) else list(canary)

    def runs(self):
        return self._runs

    def sessions(self):
        return self._sessions

    def log_directories(self):
        return self._logs

    def canary_runs(self, host):
        assert host == "local"
        if isinstance(self._canary, Exception):
            raise self._canary
        return self._canary


def row(name, status):
    return [name, "claude", "podman", status, "/srv/app", "2026-12-01"]


@pytest.fixture
def page(qapp, monkeypatch):
    sai = FakeSai()
    page = activity_page.ActivityPage(sai)
    monkeypatch.setattr(page, "restart", lambda: None)
    yield page
    page.shutdown()
    page.deleteLater()


def fill_local(page, sai):
    page.sai = sai
    page.local_sources = page.read_sources()
    page.fill_sources()


def test_running_sources_come_first_then_a_line_then_the_stopped_ones(page, tmp_path):
    from pathlib import Path
    sai = FakeSai(runs={"claude-1": {"workspace": "/srv/one"}},
                  sessions=[row("old", "stopped"), row("busy", "running"), row("pausing", "paused"),
                            row("lost", "orphaned"), row("dead", "damaged")],
                  logs=[Path(tmp_path / "app-1234")])
    fill_local(page, sai)
    shown = items(page.source)
    divider = shown.index(DIVIDER)
    # (A-Z by the name of the session or run, not by the word before it)
    assert shown[:divider] == ["Session: busy (running)", "Running: claude-1 (/srv/one)", "Session: lost (orphaned)",
                               "Session: pausing (paused)"]
    assert shown[divider + 1:] == ["Session: dead (damaged)", "Session: old (stopped)",
                                   "Project: app-1234 (every run)"]  # (a folder after the sessions)
    assert shown.count(DIVIDER) == 1


def test_no_line_when_only_one_kind_is_there(page):
    fill_local(page, FakeSai(sessions=[row("a", "stopped"), row("b", "stopped")]))
    assert DIVIDER not in items(page.source)
    fill_local(page, FakeSai(sessions=[row("a", "running"), row("b", "running")]))
    assert DIVIDER not in items(page.source)


def test_the_line_cannot_be_chosen_and_never_breaks_the_selection(page):
    sai = FakeSai(sessions=[row("busy", "running"), row("old", "stopped")])
    fill_local(page, sai)
    line = items(page.source).index(DIVIDER)
    flags = page.source.model().flags(page.source.model().index(line, 0))
    assert not flags & Qt.ItemFlag.ItemIsEnabled and not flags & Qt.ItemFlag.ItemIsSelectable
    assert page.source.itemData(line) is None
    # The chosen stopped session stays chosen when the list is read again (the line moves, the choice does not).
    page.source.setCurrentIndex(items(page.source).index("Session: old (stopped)"))
    fill_local(page, FakeSai(sessions=[row("busy", "running"), row("new", "running"), row("old", "stopped")]))
    assert page.source.currentText() == "Session: old (stopped)"
    assert page.source.currentData() == ["--session", "old"]
    # A session that started in the meantime moves above the line; the choice follows it.
    fill_local(page, FakeSai(sessions=[row("busy", "running"), row("old", "running")]))
    assert page.source.currentText() == "Session: old (running)" or page.source.currentData() == ["--session", "old"]
    assert page.source.currentData() is not None


def test_the_first_choice_is_never_the_line(page):
    fill_local(page, FakeSai(sessions=[row("old", "stopped")]))
    assert page.source.currentData() == ["--session", "old"]
    page.source.clear()
    fill_local(page, FakeSai(sessions=[row("busy", "running"), row("old", "stopped")]))
    assert page.source.currentData() == ["--session", "busy"]


def test_the_runs_the_canaries_tab_lists_are_offered_too(page):
    canary = [
        {"run": "claude-1", "started": "2026-12-01T10:00:00Z", "status": "active", "events": 2, "alerts": 1},
        {"run": "session-ghost", "started": "2026-12-02T10:00:00Z", "status": "ended", "events": 7, "alerts": 0},
        {"run": "codex-9", "started": "2026-12-03T10:00:00Z", "status": "abandoned", "events": 0, "alerts": 0},
        {"run": "session-old", "started": "2026-12-04T10:00:00Z", "status": "ended", "events": 1, "alerts": 0},
        {"run": "bad run!", "status": "ended"}]
    sai = FakeSai(runs={"claude-1": {"workspace": "/srv/one"}}, sessions=[row("old", "stopped")], canary=canary)
    fill_local(page, sai)
    shown = items(page.source)
    divider = shown.index(DIVIDER)
    # claude-1 runs (already listed above the line) and session-old is the session "old" (its run): neither twice;
    # an unsafe name is dropped; the others are listed, as the Canaries tab shows them.
    assert shown[:divider] == ["Running: claude-1 (/srv/one)"]
    assert shown[divider + 1:] == ["Run: codex-9 (abandoned, 2026-12-03 10:00)", "Session: old (stopped)",
                                   "Run: session-ghost (ended, 2026-12-02 10:00)"]
    ended = page.source.findText("Run: session-ghost (ended, 2026-12-02 10:00)")
    assert page.source.itemData(ended) == ["session-ghost"]


def test_an_active_canary_run_without_a_registry_entry_is_not_running(page):
    """status "active" with a launcher that is gone is "abandoned" in the log itself; "active" and not in the
    registry (another account's, this read raced) is listed under the line: nothing here says it runs."""
    sai = FakeSai(canary=[{"run": "claude-7", "started": "2026-12-01T10:00:00Z", "status": "active", "events": 0,
                           "alerts": 0}])
    fill_local(page, sai)
    assert items(page.source) == ["Run: claude-7 (active, 2026-12-01 10:00)"]


def test_a_failing_canary_read_leaves_the_rest(page):
    fill_local(page, FakeSai(sessions=[row("a", "running")], canary=ValueError("no canaries here")))
    assert items(page.source) == ["Session: a (running)"]


def test_another_hosts_sources_are_grouped_the_same_way(page, monkeypatch):
    monkeypatch.setattr(page, "host", lambda: "ct1")
    page.listing_token = 5
    found = [instance("session", "old", "stopped"), instance("run", "claude-2", "running"),
             instance("session", "busy", "running"), instance("mcp", "ignored", "running")]
    found = backend_listing(found, [{"run": "session-ghost", "started": "2026-12-02T10:00:00Z", "status": "ended",
                                     "events": 1, "alerts": 0}])
    page.remote_listed("ct1", 5, found, None)
    shown = items(page.source)
    divider = shown.index(DIVIDER)
    assert shown[:divider] == ["Session: busy (running)", "Running: claude-2 (/srv/app)"]
    assert shown[divider + 1:] == ["Session: old (stopped)", "Run: session-ghost (ended, 2026-12-02 10:00)"]
    # The remote listing without the canary runs (an older sandbox-ai there) is a plain list, as before.
    page.listing_token = 6
    page.remote_listed("ct1", 6, [instance("session", "x", "running")], None)
    assert items(page.source) == ["Session: x (running)"]


def backend_listing(instances, runs):
    listing = activity_page.Listed(instances)
    listing.runs = runs
    return listing


def test_the_picker_is_read_in_german_with_the_same_line(page):
    i18n.set_language("de")
    try:
        fill_local(page, FakeSai(sessions=[row("busy", "running"), row("old", "stopped")],
                                 canary=[{"run": "x-1", "started": "2026-12-01T10:00:00Z", "status": "ended"}]))
        shown = items(page.source)
        assert DIVIDER in shown and shown[0].startswith("Sitzung: busy")
        assert any(text.startswith("Lauf: x-1") for text in shown)
    finally:
        i18n.set_language("en")


def test_the_canaries_run_box_lists_the_active_first_then_a_line(qapp):
    view = canaries_view.CanariesView(FakeSai())
    runs = [{"run": "a-1", "status": "ended", "events": 1, "alerts": 0},
            {"run": "b-2", "status": "active", "events": 2, "alerts": 1},
            {"run": "c-3", "status": "abandoned", "events": 0, "alerts": 0}]
    view.token = 1
    view.runs_listed(1, runs, None)
    shown = items(view.run_box)
    assert shown == ["b-2 (active, 2 events, 1 alerts)", DIVIDER, "a-1 (ended, 1 events, 0 alerts)",
                     "c-3 (abandoned, 0 events, 0 alerts)"]
    assert view.chosen_run() == "b-2"
    view.run_box.setCurrentIndex(3)
    view.runs_listed(1, list(reversed(runs)), None)
    assert view.chosen_run() == "c-3"
    view.deleteLater()


def test_the_ended_runs_of_a_host_are_asked_within_the_time_the_listing_has_left(page):
    """Review 0.2.77 (hosts): the starts of a host (60 s) and then its canary runs (60 s) were read in one job that is ended
    after 90 s: a slow host lost the starts it had answered. The runs' own wait is the short one."""
    asked = []

    class Host(FakeSai):
        def host_instances(self, host):
            return [instance("session", "x", "running")]

        def canary_runs(self, host, timeout=60):
            asked.append(timeout)
            return []
    listing = page.read_remote_sources.__func__(types.SimpleNamespace(sai=Host()), "ct1")
    assert [i.name for i in listing] == ["x"] and asked and asked[0] <= 25
