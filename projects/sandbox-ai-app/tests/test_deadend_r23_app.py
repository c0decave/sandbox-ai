"""Dead-end round R23 in the app (hosts, install, update, doctor, uninstall): what sandbox-ai refuses or cannot do
there is offered as a button in place - never "Saved." with nothing done."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication  # noqa: E402

from sandbox_ai_app import said_fix, updates_view, widgets  # noqa: E402
from test_hosts_page import env  # noqa: E402,F401
from test_r4_said_fix import Window, box_of, flush, words_of  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[3]
NO_BUS = "Failed to connect to bus: No medium found"


@pytest.fixture
def window(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(said_fix, "NOTED", {})
    monkeypatch.setattr(said_fix, "SEEN", [])
    one = Window()
    one.show()
    yield one
    for top in QApplication.topLevelWidgets():
        if top is not one and top.isVisible() and top.parent() is not None:
            top.close()
    one.close()
    one.deleteLater()
    qapp.processEvents()


def update_mode_said(tmp_path):
    """What `sandbox-ai update mode notify --json` says on a host without a systemd user session (the real
    command; systemctl --user answers NO_BUS)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "systemctl").write_text(f'#!/bin/sh\necho "{NO_BUS}" >&2\nexit 1\n')
    (bin_dir / "systemctl").chmod(0o755)
    (tmp_path / "home").mkdir()
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path / "home"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache"), "LANG": "C.UTF-8"}
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "main.py"), "update", "mode", "notify",
                           "--json"], capture_output=True, text=True, env=env, timeout=120, stdin=subprocess.DEVNULL)
    assert done.returncode == 1, (done.stdout, done.stderr)
    return done.stderr


def test_an_update_mode_whose_timer_waits_for_linger_offers_it_as_a_button(window, qapp, tmp_path):
    said = update_mode_said(tmp_path)
    window.sai.has_update_mode = lambda: False  # (nothing read in the background: only the answer below)
    panel = updates_view.UpdatesPanel(window.sai, window)
    window.page.layout().addWidget(panel)
    # (the backend's set_update_mode: the last 500 characters of what it said, as its ValueError)
    panel.mode_set(None, ValueError(said.strip()[-500:]))
    box = box_of(qapp)
    assert "copy these lines" not in words_of(box) and "its timer is not" in words_of(box)
    QTest.mouseClick(box.findChild(QAbstractButton, "said_fix_button"), Qt.MouseButton.LeftButton)
    flush(qapp)
    assert window.ran and window.ran[0][0] == "ROOT" and "sudo loginctl enable-linger" in window.ran[0][2], window.ran
    assert panel.status.text() != "Saved."


def test_a_host_that_cannot_reach_the_release_server_is_offered_this_machines_copy(qapp, env, monkeypatch):
    """`hosts update ct1` on a host that cannot reach the release server answers "fix": "from-here" (the CLI asks
    it on a terminal, the web shows the button): the Hosts page offered nothing - only for "no published release"."""
    from sandbox_ai_app import backend
    from sandbox_ai_app.hosts_page import HostsPage
    from test_hosts_page import choose
    sai = backend.SandboxAI()
    if not sai.hosts_supported() or not sai.host_update_from_here_supported():
        pytest.skip("this sandbox-ai cannot update hosts from its own copy")
    sai.host_add("ct1", "admin@192.0.2.10", 22, "", "")
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {
        "ct1": {"version": "0.1.60", "available": None, "update": None, "kind": "user"}})
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120: (0, "{}", ""))
    asked, answers = [], [
        {"name": "ct1", "before": "0.1.60", "after": None, "fix": "from-here",
         "error": "install.sh: cannot reach api.github.com: [Errno 111] Connection refused; this machine's copy can "
                  "update it (--from-here)"},
        {"name": "ct1", "before": "0.1.60", "after": "0.1.78", "changed": True, "error": None, "notes": []}]
    monkeypatch.setattr(sai, "host_update", lambda name, sudo=None, from_here=False: asked.append(
        (name, from_here)) or answers.pop(0))
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page = HostsPage(sai, lambda argv, title: None)
    choose(page, "ct1")
    page.update_host()
    assert asked == [("ct1", False), ("ct1", True)], asked
    assert "cannot reach api.github.com" in widgets.SHOWN[0][1], widgets.SHOWN
    assert "ct1: 0.1.60 -> 0.1.78" in page.updates.toPlainText()
    page.close()


# --- the live bug (user 2026-12-29): Update what runs there… closed while it runs looked as if nothing had started ---

class SlowHost:
    """A host whose `outdated --update` runs until RELEASE is set, saying image 3 of 14 first (as the real one does on
    standard error, through watching())."""

    def __init__(self):
        import threading
        from test_outdated_view import found
        self.data, self.calls, self.release, self.fail = found(), [], threading.Event(), False
        self.output = None

    def has_update_mode(self):
        return False

    def has_outdated(self):
        return True

    def hosts_supported(self):
        return True

    def outdated(self, host="local", refresh=False, check=False, only=None):
        self.calls.append(("outdated", host))
        return self.data

    def watching(self, output=None, cancelled=None, errors_only=False):
        import contextlib
        self.output = output
        return contextlib.nullcontext()

    def outdated_update(self, host="local", restart=False, only=None):
        self.calls.append(("update", host, tuple(only or ())))
        self.output("sandbox-ai outdated: image 3 of 14: building codex\n")
        assert self.release.wait(30)
        if self.fail:
            raise ValueError("the build of codex failed: no space left on the device")
        self.data = {**self.data, "items": []}
        return {**self.data, "done": {"images": [{"name": "codex", "status": "updated"}], "running": []}}, []


@pytest.fixture
def quiet_runs(monkeypatch):
    from sandbox_ai_app import minimized
    monkeypatch.setattr(updates_view, "_runs", [])
    monkeypatch.setattr(updates_view, "DIALOGS", {})
    monkeypatch.setattr(updates_view, "ask_first", lambda *a, **k: True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    yield
    minimized.windows().forget_all()


@pytest.mark.parametrize("fail", [False, True])
def test_closing_update_what_runs_there_never_ends_it_and_reopening_shows_the_same_run(qapp, quiet_runs, fail):
    from conftest import wait_until
    from sandbox_ai_app import minimized
    from PySide6.QtWidgets import QWidget
    sai, page = SlowHost(), QWidget()
    sai.fail = fail
    dialog = updates_view.open_outdated(page, sai, "nas")
    panel = dialog.panel
    assert wait_until(qapp, lambda: panel.data is not None)
    panel.update_all()
    ok = wait_until(qapp, lambda: updates_view.runs().line("nas") == "Updating… image 3 of 14: codex", timeout=5)
    if not ok:
        sai.release.set()
    assert ok, (panel.host(), updates_view.runs().lines, sai.calls, panel.status.text())
    dialog.close()  # mid-run: quietly into the status bar's indicator, the run goes on
    flush(qapp)
    assert not dialog.isVisible() and panel.task.running and dialog in minimized.windows().minimized
    assert widgets.SHOWN == [], "closing asks nothing"
    # opened again (the Hosts page's button, the row's double-click): the same window with the same run
    assert updates_view.open_outdated(page, sai, "nas") is dialog and dialog.isVisible()
    assert dialog not in minimized.windows().minimized and "Image 3 of 14: codex" in panel.progress.text()
    # a second Update all for the same host - the Images page's Rebuild outdated - starts no run beside it
    other = updates_view.open_outdated(page, sai, "nas", only=["image"], ask=True)
    assert other is dialog, "the running one is shown"
    dialog.close()
    sai.release.set()
    assert wait_until(qapp, lambda: not panel.task.running)
    flush(qapp)
    assert [c for c in sai.calls if c[0] == "update"] == [("update", "nas", ())], "one run, never two"
    line = updates_view.runs().line("nas")
    if fail:
        assert "no space left" in line and updates_view.runs().failed("nas")
        assert any("no space left" in text for _title, text, _details in widgets.SHOWN), "an error is said"
    else:
        assert line == "Built again: codex" and widgets.SHOWN == [], "quiet on success: the row says it"
    again = updates_view.open_outdated(page, sai, "nas")
    assert again is dialog and (("no space left" in panel.failed.text()) if fail else
                                panel.status.text() == "Built again: codex"), "its result, on reopen"
    dialog.close()
    page.deleteLater()


def test_the_hosts_row_shows_a_run_whose_window_is_closed(qapp, env, quiet_runs, monkeypatch):
    from sandbox_ai_app import backend
    from sandbox_ai_app.hosts_page import HostsPage
    sai = backend.SandboxAI()
    if not sai.hosts_supported():
        pytest.skip("this sandbox-ai has no hosts")
    sai.host_add("nas", "admin@192.0.2.10", 22, "", "")
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {
        "nas": {"version": "0.1.60", "available": None, "update": None, "kind": "user"}})
    page = HostsPage(sai, lambda argv, title: None)
    page.load_hosts()
    row = widgets.find_row(page.table, "nas")
    panel = type("Panel", (), {"task": type("T", (), {"running": True})(), "objectName": lambda self: "p",
                               "window": lambda self: None})()
    updates_view.runs().begin("nas", panel)
    updates_view.runs().say("nas", "Updating… image 3 of 14: codex")
    assert page.table.item(row, 3).text() == "Updating… image 3 of 14: codex"
    opened = []
    monkeypatch.setattr(updates_view, "open_outdated", lambda parent, sai_, host, **k: opened.append(host))
    page.row_double_clicked(page.table.item(row, 0))
    assert opened == ["nas"]
    panel.task.running = False
    updates_view.runs().end("nas", panel, "Built again: codex")
    assert page.table.item(row, 3).text() == "Built again: codex"
    page.close()


def test_a_closed_windows_title_in_the_status_bar_says_what_its_run_does(qapp, quiet_runs):
    from conftest import wait_until
    from PySide6.QtWidgets import QWidget
    sai, page = SlowHost(), QWidget()
    dialog = updates_view.open_outdated(page, sai, "nas")
    assert wait_until(qapp, lambda: dialog.panel.data is not None)
    dialog.panel.update_all()
    ok = wait_until(qapp, lambda: "image 3 of 14: codex" in dialog.windowTitle(), timeout=5)
    sai.release.set()
    assert ok, dialog.windowTitle()
    assert dialog.windowTitle() == "What runs on nas – Updating… image 3 of 14: codex"
    assert wait_until(qapp, lambda: not dialog.panel.task.running)
    flush(qapp)
    assert dialog.windowTitle() == "What runs on nas"
    dialog.close()
    page.deleteLater()


class ElsewhereHost(SlowHost):
    """A host where an update runs that no window of this app started (a terminal's, the web page's, the app's before
    a restart): its listing names it, --follow follows it."""

    def __init__(self):
        super().__init__()
        self.data = {**self.data, "running": {"line": "sandbox-ai outdated: image 2 of 5: building codex",
                                              "started": 1}}

    def outdated_follow(self, host="local"):
        self.calls.append(("follow", host))
        self.output("sandbox-ai outdated: image 3 of 5: building gemini\n")
        assert self.release.wait(30)
        self.data = {**self.data, "items": [], "running": None}
        return {**self.data, "done": {"images": [{"name": "gemini", "status": "updated"}], "running": []}}, []

    def knows_outdated_follow(self, host="local"):
        return True

    def outdated_stop(self, host="local"):
        self.calls.append(("stop", host))


def test_an_update_started_elsewhere_is_followed_when_the_window_opens(qapp, quiet_runs):
    from conftest import wait_until
    from PySide6.QtWidgets import QWidget
    sai, page = ElsewhereHost(), QWidget()
    dialog = updates_view.open_outdated(page, sai, "nas", ask=True)
    ok = wait_until(qapp, lambda: updates_view.runs().line("nas") == "Updating… image 3 of 5: gemini", timeout=5)
    if not ok:
        sai.release.set()
    assert ok, (sai.calls, updates_view.runs().lines)
    assert ("update", "nas", ()) not in sai.calls, "followed, never a second run beside it"
    assert widgets.SHOWN == [], "nothing asked: Update all's question is not for a run that goes already"
    sai.release.set()
    assert wait_until(qapp, lambda: not dialog.panel.task.running)
    flush(qapp)
    assert dialog.panel.status.text() == "Built again: gemini" and updates_view.runs().line("nas") == \
        "Built again: gemini"
    assert [c for c in sai.calls if c[0] == "follow"] == [("follow", "nas")], "followed once"
    dialog.close()
    page.deleteLater()


def test_cancel_of_an_update_in_the_background_ends_it_there(qapp, quiet_runs):
    from conftest import wait_until
    from PySide6.QtWidgets import QWidget
    sai, page = ElsewhereHost(), QWidget()
    sai.data = {**sai.data, "running": None}
    dialog = updates_view.open_outdated(page, sai, "nas")
    assert wait_until(qapp, lambda: dialog.panel.data is not None)
    dialog.panel.update_all()
    assert wait_until(qapp, lambda: dialog.panel.task.running)
    dialog.panel.task.cancel()
    sai.fail = True  # (its following was ended: the call fails, as a killed one does)
    sai.release.set()
    assert wait_until(qapp, lambda: ("stop", "nas") in sai.calls, timeout=5), sai.calls
    dialog.close()
    page.deleteLater()


def test_the_app_runs_update_all_in_the_background_where_the_host_knows_it_and_reads_a_running_one(env, monkeypatch):
    from sandbox_ai_app import backend
    sai = backend.SandboxAI()
    sent = []
    answer = json.dumps({"items": [], "running": {"line": "sandbox-ai outdated: image 3 of 14: building codex",
                                                  "started": 5, "pid": 7},
                         "done": {"images": [{"name": "codex", "status": "updated"}], "running": [], "errors": []}})
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=None: sent.append((host, args)) or (0, answer, ""))
    monkeypatch.setattr(sai, "require_options", lambda *a: None)
    monkeypatch.setattr(sai, "host_command_options", lambda host, *c: {"--json", "--only"} if host == "old" else
                        {"--json", "--only", "--background", "--follow", "--stop"})
    data, errors = sai.outdated_update()
    assert sent[-1] == ("local", ("outdated", "--update", "--yes", "--json", "--background")) and errors == []
    assert data["running"] == {"line": "sandbox-ai outdated: image 3 of 14: building codex", "started": 5}
    sai.outdated_update(host="nas")
    assert "--background" in sent[-1][1]
    sai.outdated_update(host="old")
    assert "--background" not in sent[-1][1], "a host before it: the update goes as before"
    sai.outdated_follow(host="nas")
    assert sent[-1] == ("nas", ("outdated", "--follow", "--json"))
    sai.outdated_stop(host="nas")
    assert sent[-1] == ("nas", ("outdated", "--stop", "--json"))


def test_the_hosts_row_shows_an_update_started_elsewhere_and_opens_it(qapp, env, quiet_runs, monkeypatch):
    from sandbox_ai_app import backend
    from sandbox_ai_app.hosts_page import HostsPage
    sai = backend.SandboxAI()
    if not sai.hosts_supported():
        pytest.skip("this sandbox-ai has no hosts")
    sai.host_add("nas", "admin@192.0.2.10", 22, "", "")
    page = HostsPage(sai, lambda argv, title: None)
    page.load_hosts()
    page.versions["nas"] = {"version": "0.2.91", "kind": "user", "updating": "image 3 of 14: building codex"}
    page.show_hosts()
    row = widgets.find_row(page.table, "nas")
    assert page.table.item(row, 3).text() == "Updating… image 3 of 14: building codex"
    opened = []
    monkeypatch.setattr(updates_view, "open_outdated", lambda parent, sai_, host, **k: opened.append(host))
    page.row_double_clicked(page.table.item(row, 0))
    assert opened == ["nas"], "its window follows it there"
    page.close()
