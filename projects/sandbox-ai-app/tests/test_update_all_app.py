"""Update everything… in the app (the user, 2026-12-25: one button for `sandbox-ai update --all`): Settings › Updates
has it; it shows the plan (`update --all --dry-run --json`), asks once (its Update button), shows each step's progress
and the end (what failed first), asks about the running sessions on an older image inside the same dialog, and offers
the hosts where there are some. No explanation line is shown all the time. The last test runs the real ./sandbox-ai."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, update_all_view, updates_view, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

PLAN = {"version": "0.2.86", "dry_run": True,
        "self": {"do": True, "done": False, "installed": "0.2.86", "available": "0.2.87", "can": True,
                 "what": "0.2.86 -> 0.2.87 (signed by a trusted key)"},
        "catalogs": {"problems": [], "instances": [],
                     "items": [{"kind": "mcp", "name": "radare2", "what": "image 111 -> 222"}]},
        "images": {"build": [{"target": "claude", "kind": "agent", "label": "claude", "args": ["claude"],
                              "why": "sandbox-ai builds it from other files now", "used_by": ["web"],
                              "running": ["web"], "image": "localhost/claude-sandbox:latest"}],
                   "left": [{"target": "codex", "label": "codex", "why": "current", "used_by": ["api"]}],
                   "note": None, "after_self": True},
        "restart": {"mode": "ask", "old": [], "running": ["web"]}, "hosts": []}
DONE = {"plan": PLAN,
        "results": [{"step": "self", "name": "sandbox-ai", "status": "updated", "detail": "0.2.86 -> 0.2.87 installed"},
                    {"step": "catalogs", "name": "radare2", "status": "failed", "detail": "radare2: pulling failed"},
                    {"step": "images", "name": "claude", "status": "updated", "detail": "rebuilt"}],
        "restart": {"pending": [{"name": "web", "kind": "session", "images": ["localhost/claude-sandbox:latest"],
                                 "restartable": True, "host": None},
                                {"name": "m1", "kind": "session", "images": ["x"], "restartable": True,
                                 "host": "mac"}]},
        "updated": ["sandbox-ai", "image claude"], "failed": ["radare2"], "left": [], "ok": False}


class FakeSai:
    def __init__(self, hosts=()):
        self.calls, self.hosts = [], list(hosts)

    def has_update_mode(self):
        return False

    def has_outdated(self):
        return False

    def has_update_all(self):
        return True

    def remote_hosts(self):
        return list(self.hosts)

    def watching(self, **kw):
        import contextlib
        self.output = kw.get("output")
        return contextlib.nullcontext()

    def update_all_plan(self, hosts=(), newest=False):
        self.calls.append(("plan", tuple(hosts), newest))
        return backend.update_all_data({"plan": {**PLAN, "hosts": [{"name": name, "plan": None, "note": "its "
                                        "sandbox-ai is updated first; what it runs is looked at after that"}
                                                                  for name in hosts]}})["plan"]

    def update_all_run(self, hosts=(), newest=False):
        self.calls.append(("run", tuple(hosts), newest))
        self.output("sandbox-ai update: step 3 of 4: images: building claude (1 of 1)\n")
        return backend.update_all_data(DONE), 1

    def update_all_restart(self, pending):
        self.calls.append(("restart", tuple((entry.get("host"), entry["name"]) for entry in pending)))
        return [{"name": "web", "host": None, "ok": True, "said": ""},
                {"name": "m1", "host": "mac", "ok": False, "said": "its new start failed: no room"}]


def test_the_answer_is_checked_and_bounded():
    data = backend.update_all_data({"plan": {**PLAN, "images": {**PLAN["images"], "build": [
        {"label": "x\x1b[31m", "why": "w" * 5000, "used_by": ["a"] * 500, "args": ["x"]}, "junk"]}}})
    build = data["plan"]["images"]["build"]
    assert len(build) == 1 and "\x1b" not in build[0]["label"] and len(build[0]["why"]) <= 300
    assert len(build[0]["used_by"]) <= 50
    with pytest.raises(ValueError):
        backend.update_all_data({"plan": "no"})
    with pytest.raises(ValueError):
        backend.update_all_data([])
    done = backend.update_all_data({**DONE, "results": [*DONE["results"], {"step": "evil", "name": "x",
                                                                           "status": "updated"}, 7]})
    assert [r["name"] for r in done["results"]] == ["sandbox-ai", "radare2", "claude"]
    assert [p["name"] for p in done["restart"]["pending"]] == ["web", "m1"]


def test_the_updates_tab_has_the_button_where_sandbox_ai_has_the_command(qapp):
    sai = FakeSai()
    panel = updates_view.UpdatesPanel(sai)
    assert panel.all_button.text() == "Update everything…" and panel.all_button.isEnabled()
    sai.has_update_all = lambda: False
    assert not updates_view.UpdatesPanel(sai).all_button.isVisibleTo(panel)


def test_the_plan_one_question_the_progress_the_end_and_the_restart_in_one_dialog(qapp, wait):
    sai = FakeSai()
    ended = []

    class Window(QtWidgets.QWidget):
        def update_ended(self, version, status):
            ended.append((version, status))
    window = Window()
    dialog = update_all_view.UpdateAllDialog(sai, window)
    dialog.show()
    assert wait(lambda: dialog.plan is not None)
    text = dialog.plan_label.text()
    assert "sandbox-ai: 0.2.86 -> 0.2.87" in text and "MCP server radare2 (image 111 -> 222)" in text
    assert "claude: sandbox-ai builds it from other files now (used by web)" in text
    assert "Not rebuilt: codex (current)" in text
    assert dialog.update_button.isEnabled() and not dialog.hosts_box.isVisibleTo(dialog), "no hosts: no picker"
    assert dialog.height() >= dialog.sizeHint().height(), "the dialog grew with the plan: no line is cut off"
    assert not dialog.restart_button.isVisibleTo(dialog)
    assert sai.calls == [("plan", (), False)], "nothing runs before the one question (the Update button)"
    dialog.update_button.click()
    assert wait(lambda: dialog.result is not None)
    assert ("run", (), False) in sai.calls
    assert "step 3 of 4: images: building claude" in dialog.task.output.toPlainText(), "each step's progress"
    assert dialog.failed.text() == "Failed: radare2 (radare2: pulling failed)" and dialog.failed.isVisibleTo(dialog)
    assert dialog.failed.property("role") == "notice-error", "what failed is an error, not a line among others"
    assert dialog.layout().indexOf(widgets.room_of(dialog.failed)) < \
        dialog.layout().indexOf(widgets.room_of(dialog.summary)), "and comes first"
    assert dialog.summary.text() == "Updated: sandbox-ai (0.2.86 -> 0.2.87 installed); image claude"
    assert dialog.height() >= dialog.sizeHint().height(), "nothing of it is cut off"
    assert ended == [("0.2.87", 0)], "the window offers Restart the app; nothing restarts by itself"
    assert dialog.restart_button.isVisibleTo(dialog) and "web, mac: m1" in dialog.restart_label.text()
    assert not [call for call in sai.calls if call[0] == "restart"], "asked first"
    dialog.restart_button.click()
    assert wait(lambda: any(call[0] == "restart" for call in sai.calls))
    assert sai.calls[-1] == ("restart", ((None, "web"), ("mac", "m1")))
    assert wait(lambda: "Restarted: web" in dialog.restart_label.text())
    assert "Not restarted: mac: m1 (its new start failed: no room)" in dialog.restart_label.text().splitlines()[0]
    assert not dialog.restart_button.isVisibleTo(dialog), "asked once"


def test_not_now_leaves_the_sessions_and_says_so(qapp, wait):
    sai = FakeSai()
    dialog = update_all_view.UpdateAllDialog(sai)
    dialog.show()
    assert wait(lambda: dialog.plan is not None)
    dialog.update_button.click()
    assert wait(lambda: dialog.restart_button.isVisibleTo(dialog))
    dialog.later_button.click()
    assert not dialog.restart_button.isVisibleTo(dialog) and "web" in dialog.restart_label.text()
    assert not [call for call in sai.calls if call[0] == "restart"]


def test_hosts_are_offered_where_there_are_some_and_the_plan_follows_the_choice(qapp, wait):
    sai = FakeSai(hosts=["mac", "nas"])
    dialog = update_all_view.UpdateAllDialog(sai)
    dialog.show()
    assert wait(lambda: dialog.plan is not None)
    assert dialog.hosts_box.isVisibleTo(dialog) and [box.text() for box in dialog.host_boxes] == ["mac", "nas"]
    assert not any(box.isChecked() for box in dialog.host_boxes), "this machine only, unless chosen"
    dialog.host_boxes[0].setChecked(True)
    assert wait(lambda: ("plan", ("mac",), False) in sai.calls)
    assert wait(lambda: "mac: its sandbox-ai is updated first" in dialog.plan_label.text())
    dialog.newest.setChecked(True)
    assert wait(lambda: ("plan", ("mac",), True) in sai.calls)
    assert wait(lambda: dialog.update_button.isEnabled())
    dialog.update_button.click()
    assert wait(lambda: ("run", ("mac",), True) in sai.calls)


def test_a_plan_that_cannot_be_read_is_said_and_nothing_can_be_started(qapp, wait):
    sai = FakeSai()

    def broken(hosts=(), newest=False):
        raise ValueError("sandbox-ai update: no answer")
    sai.update_all_plan = broken
    dialog = update_all_view.UpdateAllDialog(sai)
    dialog.show()
    assert wait(lambda: "no answer" in dialog.plan_label.text())
    assert not dialog.update_button.isEnabled()


def test_no_line_of_explanation_is_shown_all_the_time(qapp, wait):
    dialog = update_all_view.UpdateAllDialog(FakeSai())
    dialog.show()
    assert wait(lambda: dialog.plan is not None)
    shown = [label.text() for label in dialog.findChildren(QtWidgets.QLabel) if label.isVisibleTo(dialog)]
    assert shown == [dialog.plan_label.text()], shown


def test_the_texts_are_in_german_polish_and_finnish(qapp, wait):
    assert i18n.text_in("de", "Update everything…") == "Alles aktualisieren…"
    for language in ("de", "pl", "fi"):
        for key in ("Update everything…", "Update everything", "Reading what is here…", "Restart them",
                    "Not now", "Failed: {list}", "Updated: {list}", "Updating everything…",
                    "These still run an older image: {list}. Restart them now?"):
            assert i18n.text_in(language, key, list="x") != i18n.text_in("en", key, list="x"), (language, key)
    i18n.set_language("de")
    dialog = update_all_view.UpdateAllDialog(FakeSai())
    dialog.show()
    assert wait(lambda: dialog.plan is not None)
    assert dialog.windowTitle() == "Alles aktualisieren" and dialog.update_button.text() == "Aktualisieren"
    assert "Nicht neu gebaut: codex (aktuell)" in dialog.plan_label.text()


def test_the_backend_runs_the_real_command(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    sai = backend.SandboxAI()
    if not sai.has_update_all():
        pytest.skip("this sandbox-ai has no update --all")
    plan = sai.update_all_plan()
    assert plan["self"]["do"] is False and plan["images"]["build"] == [] and plan["restart"]["mode"] == "ask"
    data, status = sai.update_all_run()
    assert status == 0 and data["ok"] is True and data["restart"]["pending"] == []
