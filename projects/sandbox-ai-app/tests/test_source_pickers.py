"""The other pickers of running and stopped starts follow the Activity page's rule: what runs first, a line, then what
has stopped (the Traffic page, the Logs page of another host)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402
from test_activity_sources import DIVIDER, FakeSai, instance, items, row  # noqa: E402


def test_the_traffic_page_groups_its_sources_the_same_way(qapp, monkeypatch, tmp_path):
    from sandbox_ai_app import traffic_page
    logs = tmp_path / "logs-1"
    logs.mkdir()
    for name in ("llm-traffic-20261112-090000-gone.jsonl", "llm-traffic-20261113-090000-live.jsonl"):
        (logs / name).write_text("")
    sai = FakeSai(runs={"live": {"log_dir": str(logs)}}, sessions=[row("old", "stopped"), row("busy", "running")],
                  logs=[logs])
    page = traffic_page.TrafficPage(sai)
    monkeypatch.setattr(page, "restart", lambda: None)
    page.listed(0, None, page.read_sources(), None)
    shown = items(page.source)
    divider = shown.index(DIVIDER)
    assert shown[:divider] == ["Session: busy (running)", "Run: live · running (logs-1)"]
    assert shown[divider + 1:] == ["Session: old (stopped)", "Run: gone · 2026-11-12 09:00 (logs-1)"]
    assert page.source.currentData() == {"args": ["--session", "busy"], "run": None}
    # Read again with the stopped session chosen: the choice stays, the line is never chosen.
    page.source.setCurrentIndex(shown.index("Session: old (stopped)"))
    page.listed(0, None, page.read_sources(), None)
    assert page.source.currentData() == {"args": ["--session", "old"], "run": None}
    page.deleteLater()


def test_the_traffic_page_groups_another_hosts_sources(qapp, monkeypatch):
    from sandbox_ai_app import traffic_page
    sai = FakeSai()
    sai.host_instances = lambda host: [instance("session", "old", "stopped"), instance("session", "busy", "running"),
                                       instance("run", "r1", "running")]
    page = traffic_page.TrafficPage(sai)
    monkeypatch.setattr(page, "restart", lambda: None)
    page.listed(0, None, page.remote_sources("ct1"), None)
    assert items(page.source) == ["Session: busy (running)", "Run: r1 · running (ct1)", DIVIDER,
                                  "Session: old (stopped)"]
    page.deleteLater()


def test_the_logs_page_of_a_host_groups_its_sources_the_same_way(qapp, monkeypatch):
    from sandbox_ai_app import ui
    page = ui.ConnectionsPage(backend.SandboxAI())
    monkeypatch.setattr(page, "host", lambda: "ct1")
    monkeypatch.setattr(page, "source_changed", lambda: None)
    page.remote_token = 4
    found = [instance("session", "old", "stopped"), instance("run", "r1", "running"),
             instance("session", "busy", "running")]
    page.remote_listed("ct1", 4, None, found, None)
    shown = items(page.directory)
    assert shown == ["Running: r1 (/srv/app)", "Session: busy (running)", DIVIDER, "Session: old (stopped)"]
    assert page.directory.currentData() == ["r1"]
    # The choice survives the next listing; the line is never chosen.
    page.directory.setCurrentIndex(shown.index("Session: old (stopped)"))
    page.remote_listed("ct1", 4, None, found, None)
    assert page.directory.currentData() == ["--session", "old"]
    # A folder typed in goes below the line, not chosen away either.
    page.browse_typed = page.typed_source(["--log-dir", "/srv/logs/x"])
    page.remote_sources.append(page.browse_typed)
    page.fill_remote_sources(["--log-dir", "/srv/logs/x"])
    assert items(page.directory)[-1] == "Folder: /srv/logs/x" and items(page.directory).count(DIVIDER) == 1
    assert page.directory.currentData() == ["--log-dir", "/srv/logs/x"]
    assert widgets.SOURCE_DIVIDER == DIVIDER
    page.deleteLater()
