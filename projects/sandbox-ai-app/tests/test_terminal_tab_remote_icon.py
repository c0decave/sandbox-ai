"""A terminal tab says where its command runs (user 2026-11-30): a tab of another host has its host in the tooltip and
a host behind its icon (server or cloud: since 2026-12-15, test_tab_icons.py); a tab of this machine has its icon
(its kind's) and no host. The old globe stays a drawing of the app's."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from conftest import open_tab  # noqa: E402
from sandbox_ai_app import button_icons, widgets  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401


@pytest.fixture
def page(terminal, stub_web, sai, monkeypatch):
    monkeypatch.setattr(widgets, "SHOWN", [])
    found = terminal.TerminalsPage(stub_web, sai=sai)
    yield found
    found.close_all()
    found.deleteLater()


def fake_ssh(tmp_path):
    tool = tmp_path / "sshbin" / "ssh"
    tool.parent.mkdir(exist_ok=True)
    tool.write_text("#!/bin/sh\nexec sleep 60\n")
    tool.chmod(0o755)
    return str(tool)


def test_a_tab_of_another_host_has_the_remote_icon_and_its_host_in_the_tooltip(page, tmp_path, monkeypatch):
    monkeypatch.setattr(page, "host_of", lambda argv: "ct1")
    view = open_tab(page, [fake_ssh(tmp_path), "-tt", "ct1", "sandbox-ai attach web"], "ct1: web")
    index = page.tabs.indexOf(view)
    assert view.start_host == "ct1"
    assert not page.tabs.tabIcon(index).isNull(), "another host: its icon"
    assert page.tabs.tabToolTip(index).startswith("On ct1: ")


def test_a_tab_of_this_machine_has_its_kinds_icon_and_no_host(page, sai):
    view = open_tab(page, sai.command("attach", "web"), "web")
    index = page.tabs.indexOf(view)
    assert not page.tabs.tabIcon(index).isNull() and not page.tabs.tabToolTip(index).startswith("On ")
    build = open_tab(page, ["sh", "-c", "sleep 30"], "build")
    assert not page.tabs.tabIcon(page.tabs.indexOf(build)).isNull()
    assert not page.tabs.tabToolTip(page.tabs.indexOf(build)).startswith("On ")


def test_the_remote_drawing_is_one_of_the_apps_own():
    assert "remote" in button_icons.SVGS and button_icons.SVGS["remote"].startswith("<svg")


def test_the_sessions_host_below_the_tabs_follows_the_tab_shown(page, sai, tmp_path, monkeypatch):
    """User 2026-12-09: "bei Terminals wird unten nicht der Host angezeigt, auf dem das Terminal gerade läuft" - the
    host of the Sessions list below the tabs stayed where it was. Showing a tab of another host shows that host's
    sessions there; a tab of this machine this machine's; a tab that is no session's leaves it as it is."""
    monkeypatch.setattr(sai, "hosts_supported", lambda: True, raising=False)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "ct1", "ssh": "u@ct1"}], raising=False)
    page.load_hosts()
    local = open_tab(page, sai.command("attach", "web"), "web")
    monkeypatch.setattr(page, "host_of", lambda argv: "ct1" if "ct1" in argv else None)
    remote = open_tab(page, [fake_ssh(tmp_path), "-tt", "ct1", "sandbox-ai attach web"], "ct1: web")
    page.tabs.setCurrentWidget(remote)
    assert page.host.currentData() == "ct1"
    page.tabs.setCurrentWidget(local)
    assert page.host.currentData() == "local"
    plain = open_tab(page, ["sh", "-c", "sleep 30"], "build")
    page.tabs.setCurrentWidget(remote)
    page.tabs.setCurrentWidget(plain)
    assert page.host.currentData() == "ct1", "a tab of no session leaves it"


def test_the_hosts_are_read_once_for_all_the_tabs_of_one_look(page, sai, tmp_path, monkeypatch):
    """Review of 2026-12-17 (M2): mark_where read and parsed hosts.json (sai.host_entries) on the GUI thread for each
    remote tab - at every look of the page, change of theme and of a host's place. One look reads it once."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    reads = []
    monkeypatch.setattr(sai, "hosts_supported", lambda: True, raising=False)
    monkeypatch.setattr(sai, "host_entries", lambda: reads.append(1) or [
        {"name": f"ct{i}", "ssh": f"u@10.0.0.{i}"} for i in range(1, 4)], raising=False)
    monkeypatch.setattr(page, "host_of", lambda argv: next(h for h in ("ct1", "ct2", "ct3") if h in argv))
    for host in ("ct1", "ct2", "ct3"):
        open_tab(page, [fake_ssh(tmp_path), "-tt", host, "sandbox-ai attach web"], f"{host}: web")
    reads.clear()
    page.places_changed(None)
    assert len(reads) == 1, reads
    reads.clear()
    QApplication.sendEvent(page, QEvent(QEvent.Type.PaletteChange))
    assert len(reads) == 1, reads
    reads.clear()
    page.places_changed(None)
    assert len(reads) == 1, "read anew at the next look (a host added meanwhile is seen)"
