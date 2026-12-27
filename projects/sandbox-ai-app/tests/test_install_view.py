"""The menu Install (todos 2026-11-24): a checklist of what starts need - images, MCP servers, toolchains, what presets
need - on this machine or a host, with state and size, All / None, and Install…, which runs `sandbox-ai install
ITEM...` there in a terminal tab (each item's own command and checks; a pending MCP server's build asked there)."""
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from sandbox_ai_app import backend, install_view as IV, widgets  # noqa: E402

from test_ui import env, window  # noqa: E402,F401 - the isolated home and the window of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

LISTED = {"items": [
    {"id": "image:claude", "kind": "images", "name": "claude", "title": "Claude Code's image", "installed": True,
     "size": 2_000_000_000, "note": "", "pending": False, "all": True, "command": ["build", "claude"]},
    {"id": "image:codex", "kind": "images", "name": "codex", "title": "Codex's image", "installed": False,
     "size": None, "note": "a build of several minutes", "pending": False, "all": True, "command": ["build", "codex"]},
    {"id": "mcp:duckduckgo", "kind": "mcp", "name": "duckduckgo", "title": "DuckDuckGo", "installed": False,
     "size": None, "note": "an image pulled by its digest", "pending": False, "all": True, "command": []},
    {"id": "mcp:hub:nmap", "kind": "mcp", "name": "hub:nmap", "title": "Nmap", "installed": False, "size": None,
     "note": "pending", "pending": True, "all": False, "command": []},
    {"id": "mcp:brave-search", "kind": "mcp", "name": "brave-search", "title": "Brave", "installed": False,
     "size": None, "note": "needs BRAVE_API_KEY", "pending": False, "all": False, "command": []},
    {"id": "toolchain:rust", "kind": "toolchains", "name": "rust", "title": "Rust 1.99.1", "installed": False,
     "size": 150_935_140, "note": "a download", "pending": False, "all": True, "command": []},
    {"id": "preset:rust", "kind": "presets", "name": "rust", "title": "Rust", "installed": False,
     "size": 150_935_140, "note": "", "pending": False, "all": True, "command": [],
     "needs": ["image:claude", "toolchain:rust"]}], "problems": ["MCP catalogs: one catalog not read"]}


class FakeSai:
    def __init__(self, answer=None):
        self.asked, self.answer = [], answer or (0, json.dumps(LISTED), "")

    def host_run(self, host, *args, timeout=120):
        self.asked.append((host, *args))
        return self.answer

    def command(self, *args):
        return ["python3", "-I", "main.py", *args]

    def host_terminal(self, host, *args):
        return ["ssh", "-tt", host, "sandbox-ai", *args]

    def hosts_supported(self):
        return True

    def host_entries(self):
        return [{"name": "build-box", "kind": "ssh", "ssh": "me@build.example.org"}]


def wait_for(qapp, condition, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def made(qapp, sai=None, **kwargs):
    ran = []
    dialog = IV.InstallDialog(None, sai or FakeSai(), lambda argv, title, ended: ran.append((argv, title, ended)),
                              **kwargs)
    assert wait_for(qapp, lambda: dialog.reading is None and dialog.rows)
    return dialog, ran


def texts(dialog):
    found = {}
    for item, row in dialog.items():
        found[row["id"]] = [item.text(c) for c in range(4)] + [bool(item.flags() & Qt.ItemFlag.ItemIsEnabled)]
    return found


def test_the_checklist_shows_state_size_and_what_presets_need(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    dialog, _ = made(qapp)
    rows = texts(dialog)
    assert rows["image:claude"][1:3] == ["installed", "2.0 GB"] and rows["image:claude"][4] is False
    assert rows["image:codex"][1] == "not installed" and rows["image:codex"][4] is True
    assert rows["mcp:hub:nmap"][1] == "pending (built after a question)"
    assert rows["toolchain:rust"][2] == "150.9 MB"
    assert rows["preset:rust"][3] == "needs image:claude, toolchain:rust"
    groups = [dialog.tree.topLevelItem(i).text(0) for i in range(dialog.tree.topLevelItemCount())]
    assert groups == ["Agent images", "MCP servers", "Toolchains", "What presets need"]
    assert dialog.tree.topLevelItem(0).text(1) == "1 installed of 2"
    assert "one catalog not read" in dialog.status.text()
    assert not dialog.install_button.isEnabled() and dialog.install_button.text() == "Install…"
    dialog.deleteLater()


def test_all_none_and_install_run_sandbox_ai_install_in_a_terminal(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    dialog, ran = made(qapp)
    dialog.all_button.click()
    assert dialog.chosen() == ["image:codex", "mcp:duckduckgo", "toolchain:rust"], \
        "All: what --all takes - never a pending server, one that needs a secret, a preset as such"
    assert dialog.install_button.text() == "Install 3…"
    dialog.none_button.click()
    assert dialog.chosen() == [] and not dialog.install_button.isEnabled()
    for item, row in dialog.items():
        if row["id"] in ("mcp:hub:nmap", "preset:rust"):
            item.setCheckState(0, Qt.CheckState.Checked)
    dialog.install_button.click()
    (argv, title, ended), = ran
    assert argv == ["python3", "-I", "main.py", "install", "mcp:hub:nmap", "preset:rust"]
    assert title == "Install on local (this machine)"
    question = widgets.SHOWN[-1][1]
    assert "• mcp:hub:nmap" in question and "only after its own question in the terminal" in question
    dialog.deleteLater()


def test_on_a_host_it_reads_and_installs_there(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    sai = FakeSai()
    dialog, ran = made(qapp, sai, host="build-box", every=True)
    assert sai.asked[0] == ("build-box", "install", "--list", "--json")
    assert dialog.chosen() == ["image:codex", "mcp:duckduckgo", "toolchain:rust"], "Install everything…: ticked"
    dialog.install_button.click()
    assert ran[0][0] == ["ssh", "-tt", "build-box", "sandbox-ai", "install", "image:codex", "mcp:duckduckgo",
                         "toolchain:rust"]
    dialog.deleteLater()


def test_a_host_without_the_command_says_so(qapp, monkeypatch):
    sai = FakeSai(answer=(2, "", "sandbox-ai: argument COMMAND: invalid choice: 'install'"))
    dialog = IV.InstallDialog(None, sai, lambda *a: None, host="build-box")
    assert wait_for(qapp, lambda: dialog.reading is None)
    assert "has no install command yet: update it" in dialog.status.text() and dialog.rows == []
    dialog.deleteLater()


def test_the_menu_bar_has_install_with_its_entries(window):  # noqa: F811
    menus = {action.text(): action.menu() for action in window.menuBar().actions() if action.menu() is not None}
    assert "&Install" in menus
    entries = [a.text() for a in menus["&Install"].actions() if not a.isSeparator()]
    assert entries == ["Install…", "Agent images…", "MCP servers…", "Toolchains…", "What presets need…",
                       "Install everything…"]
    window.actions["install:toolchains"].trigger()
    dialog = window.install_dialog
    assert isinstance(dialog, IV.InstallDialog) and dialog.kind == "toolchains" and dialog.isVisible()
    dialog.close()


# -- a complete installation: the size first, then in the background with progress and Cancel (2026-12-13) --------------

import contextlib  # noqa: E402
import importlib.util  # noqa: E402
import threading  # noqa: E402
from pathlib import Path  # noqa: E402

CORE = Path(os.environ.get("SANDBOX_AI_HOME") or ".") / "sandbox"
GB = 10 ** 9


def core_module(name):
    spec = importlib.util.spec_from_file_location(f"core_{name}_for_install_view", CORE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def row(kind, name, installed=False, **more):
    return {"id": f"{kind}:{name}", "kind": {"image": "images", "mcp": "mcp", "toolchain": "toolchains"}[kind],
            "name": name, "title": name, "installed": installed, "size": None, "note": "", "pending": False,
            "all": True, "command": [], "download": 0, "disk": 0, "where": "podman", "estimate": False,
            "license": None, "latest": True, "secret": False, **more}


PLANNED = {"items": [
    row("image", "claude", True, size=2 * GB, disk=2 * GB),
    row("image", "codex", download=400_000_000, disk=1_200_000_000, estimate=True),
    row("mcp", "duckduckgo", download=100_000_000, disk=300_000_000, estimate=True),
    row("toolchain", "go", where="toolchains", download=48_000_000, disk=248_000_000),
    row("toolchain", "go@1.26", where="toolchains", download=47_000_000, disk=237_000_000, latest=False),
    row("toolchain", "android-sdk", where="toolchains", download=3 * GB, disk=3 * GB, estimate=True,
        license={"name": "Android SDK License", "url": "https://developer.android.com/studio/terms", "accepted": False,
                 "option": "--accept-android-sdk-license"})],
    "problems": [],
    "space": {"podman": {"path": "/store", "free": 100 * GB, "device": 1},
              "toolchains": {"path": "/tc", "free": 100 * GB, "device": 2}}}


class RunningSai(FakeSai):
    """A sandbox-ai that lists PLANNED and, for `install ... --progress json`, says SCRIPT as the command would."""

    def __init__(self, listed=None, script=None, status=0):
        super().__init__(answer=(0, json.dumps(listed or PLANNED), ""))
        self.script, self.status, self.runs, self.output, self.cancelled = script or [], status, [], None, None
        self.release = threading.Event()
        self.release.set()

    def module(self, name):
        return core_module(name)

    def progress_event(self, line):
        return core_module("transfer_progress").parse(line)

    @contextlib.contextmanager
    def watching(self, output=None, cancelled=None, errors_only=False):
        self.output, self.cancelled = output, cancelled
        yield

    def host_run(self, host, *args, timeout=120):
        if args[:1] == ("install",) and "--progress" in args:
            self.runs.append((host, *args))
            for line in self.script:
                self.output(line + "\n")
            while not self.release.wait(0.05):
                if self.cancelled():
                    return (backend.CANCELLED, "", "cancelled")
            return (self.status, "sandbox-ai install: summary\n", "")
        return super().host_run(host, *args, timeout=timeout)


def events(*items):
    return [json.dumps(item) for item in items]


def test_the_plan_below_the_list_says_what_is_ticked_costs_and_the_room(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    dialog, _ = made(qapp, RunningSai())
    assert dialog.plan_label.text() == ""
    rows = texts(dialog)
    assert rows["image:codex"][2] == "~1.2 GB" and rows["toolchain:go"][2] == "248.0 MB"
    assert rows["image:claude"][2] == "2.0 GB"
    dialog.all_button.click()
    assert dialog.chosen() == ["image:codex", "mcp:duckduckgo", "toolchain:go"], \
        "All: the newest toolchain of a name, nothing under a license"
    text = dialog.plan_label.text()
    assert "3 to install: about 548.0 MB to download, about 1.7 GB on disk" in text
    assert "Free in Podman's image store: 100.0 GB" in text and "Free in the toolchain store: 100.0 GB" in text
    dialog.deleteLater()


def test_a_plan_that_does_not_fit_warns_and_does_not_refuse(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    listed = {**PLANNED, "space": {"podman": {"path": "/store", "free": 1 * GB, "device": 1},
                                   "toolchains": {"path": "/tc", "free": 1 * GB, "device": 1}}}
    dialog, _ = made(qapp, RunningSai(listed))
    dialog.all_button.click()
    text = dialog.plan_label.text()
    assert "Not enough room in Podman's image store (/store): 1.0 GB free, about 1.7 GB needed" in text
    assert dialog.install_button.isEnabled(), "the human decides"
    # dead-end audit r2, A8: the room is freed from here (the host's storage clean-up), then the plan is read again
    from sandbox_ai_app import storage_view

    class Shown:
        class finished:  # noqa: N801 - stands for the dialog's signal
            connect = staticmethod(lambda slot: opened.append(slot))
    opened = []
    monkeypatch.setattr(storage_view, "open_dialog", lambda parent, sai, host="local", **kw: opened.append(host) or Shown)
    assert not dialog.room_button.isHidden() and "Optimize" in dialog.room_button.text()
    dialog.room_button.click()
    assert opened[0] == "local" and len(opened) == 2
    before = dialog.generation
    opened[1](0)
    assert dialog.generation == before + 1, "read again once the clean-up is closed"
    dialog.none_button.click()
    assert dialog.room_button.isHidden()
    dialog.deleteLater()


def test_install_runs_in_the_background_with_progress_and_a_summary(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    script = events(
        {"event": "phase", "phase": "installing", "step": 1, "steps": 2, "id": "image:codex", "download": 1, "disk": 2},
        {"event": "progress", "phase": "installing", "step": 1, "steps": 2, "id": "image:codex", "text": "STEP 1/9"},
        {"event": "progress", "phase": "installing", "step": 1, "steps": 2, "id": "image:codex", "state": "done",
         "ok": True, "text": "done"},
        {"event": "phase", "phase": "installing", "step": 2, "steps": 2, "id": "toolchain:go", "download": 1, "disk": 2},
        {"event": "done", "phase": "done", "ok": True, "done": ["image:codex", "toolchain:go"], "failed": [],
         "skipped": [{"id": "x", "why": "y"}], "not_run": [], "cancelled": False})
    sai = RunningSai(script=script)
    dialog, ran = made(qapp, sai)
    for item, found in dialog.items():
        if found["id"] in ("image:codex", "toolchain:go"):
            item.setCheckState(0, Qt.CheckState.Checked)
    dialog.install_button.click()
    assert ran == [], "not in a terminal"
    assert wait_for(qapp, lambda: not dialog.task.running and "Done:" in dialog.result.text())
    assert sai.runs == [("local", "install", "image:codex", "toolchain:go", "--progress", "json")] or \
        sai.runs[0][1:] == ("install", "image:codex", "toolchain:go", "--progress", "json")
    assert "Done: 2 installed, 1 skipped." in dialog.result.text()
    shown = dialog.task.output.toPlainText()
    assert "STEP 1/9" in shown and "✓ image:codex" in shown and '"event"' not in shown, "events are not output"
    assert dialog.task.bar.maximum() == 2 and dialog.task.bar.value() == 2
    assert wait_for(qapp, lambda: len([a for a in sai.asked if a[1:] == ("install", "--list", "--json")]) >= 2), \
        "the list is read again"
    dialog.deleteLater()


def test_a_failure_is_listed_with_its_why(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    script = events({"event": "done", "phase": "done", "ok": False, "done": ["image:codex"],
                     "failed": [{"id": "mcp:duckduckgo", "why": "Error: no space left on device"}], "skipped": [],
                     "not_run": [], "cancelled": False})
    dialog, _ = made(qapp, RunningSai(script=script, status=1))
    dialog.all_button.click()
    dialog.install_button.click()
    assert wait_for(qapp, lambda: not dialog.task.running and dialog.result.text().startswith("1 installed"))
    assert "mcp:duckduckgo: Error: no space left on device" in dialog.result.text()
    dialog.deleteLater()


def test_cancel_ends_the_run_and_says_what_is_left(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    sai = RunningSai(script=events(
        {"event": "phase", "phase": "installing", "step": 1, "steps": 3, "id": "image:codex"}))
    sai.release.clear()
    dialog, _ = made(qapp, sai)
    dialog.all_button.click()
    dialog.install_button.click()
    assert wait_for(qapp, lambda: dialog.task.running and "Step 1 of 3" in dialog.task.label.text())
    assert not dialog.install_button.isEnabled() and not dialog.tree.isEnabled(), "one run at a time"
    sai.final = None
    dialog.final = {"done": ["image:codex"], "not_run": ["mcp:duckduckgo", "toolchain:go"]}
    dialog.task.cancel()
    assert wait_for(qapp, lambda: not dialog.task.running and dialog.result.text().startswith("Cancelled"))
    assert "1 installed, 2 not started" in dialog.result.text() and "Install… again does the rest" in dialog.result.text()
    dialog.deleteLater()


def test_close_while_it_runs_asks_then_cancels_then_closes(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = RunningSai(script=events({"event": "phase", "phase": "installing", "step": 1, "steps": 1, "id": "image:codex"}))
    sai.release.clear()
    dialog, _ = made(qapp, sai)
    dialog.all_button.click()
    dialog.install_button.click()
    assert wait_for(qapp, lambda: dialog.task.running)
    dialog.show()
    dialog.reject()
    assert any("still running" in shown[1] for shown in widgets.SHOWN)
    assert wait_for(qapp, lambda: not dialog.task.running and not dialog.isVisible())
    dialog.deleteLater()


def test_a_license_is_accepted_only_by_a_question_naming_it(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = RunningSai(script=events({"event": "done", "phase": "done", "ok": True, "done": [], "failed": [],
                                    "skipped": [], "not_run": [], "cancelled": False}))
    dialog, _ = made(qapp, sai)
    dialog.all_button.click()
    assert "toolchain:android-sdk" not in dialog.chosen(), "All never ticks what sits under a license"
    for item, found in dialog.items():
        if found["id"] == "toolchain:android-sdk":
            item.setCheckState(0, Qt.CheckState.Checked)
    dialog.install_button.click()
    assert wait_for(qapp, lambda: sai.runs)
    args = sai.runs[0][1:]
    assert args[-4:-2] == ("--accept-license", "toolchain:android-sdk") and args[-2:] == ("--progress", "json"), args
    question = [shown for shown in widgets.SHOWN if shown[0] == "License"][-1][1]
    assert "Android SDK License" in question and "https://developer.android.com/studio/terms" in question
    assert wait_for(qapp, lambda: not dialog.task.running)
    # declined: it is left out, the rest goes on
    monkeypatch.setattr(widgets, "SHOWN", [])
    answers = iter([True, False])
    monkeypatch.setattr(IV, "confirm", lambda *a, **k: next(answers))
    sai.runs.clear()
    dialog.refresh()
    assert wait_for(qapp, lambda: dialog.reading is None and dialog.rows)
    for item, found in dialog.items():
        if found["id"] in ("toolchain:android-sdk", "image:codex"):
            item.setCheckState(0, Qt.CheckState.Checked)
    dialog.install_button.click()
    assert wait_for(qapp, lambda: sai.runs)
    assert "toolchain:android-sdk" not in sai.runs[0] and "--accept-license" not in sai.runs[0]
    assert "image:codex" in sai.runs[0]
    dialog.deleteLater()


def test_the_terminal_button_and_a_pending_server_use_a_terminal_a_sandbox_ai_without_space_too(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    sai = RunningSai()
    dialog, ran = made(qapp, sai)
    dialog.all_button.click()
    dialog.terminal_button.click()
    assert ran[-1][0] == ["python3", "-I", "main.py", "install", "image:codex", "mcp:duckduckgo", "toolchain:go"]
    old = {key: value for key, value in PLANNED.items() if key != "space"}
    dialog, ran = made(qapp, RunningSai(old))
    assert dialog.can_background is False
    dialog.all_button.click()
    dialog.install_button.click()
    assert len(ran) == 1, "an older sandbox-ai knows no --progress: a terminal, as before"
    assert dialog.plan_label.text().startswith("3 to install")
    dialog.deleteLater()
