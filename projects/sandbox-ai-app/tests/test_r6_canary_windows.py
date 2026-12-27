"""The canary's own dialog in the windows beside the Sessions page (dead-end audit r6 F4, F5, F6, F11, F16; the
forcing test of tests/test_r5_canary_refusal.py, extended to them): whatever resumes or restarts a start a canary
paused - the Checkpoints dialog's restore, the browser window's "Start it again" and its display's size, the
restart after an update, the file manager's "Open in the browser" - asks the canary's question (No first) on the
start's host; Yes sends `canaries resume` there and goes on, No sends nothing. Never the raw refusal with
"sandbox-ai canaries resume NAME" and nothing to press, and never a plain resume. And the Checkpoints dialog says
what state the start is in and shows a resume that failed."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import canary_pause, checkpoints_dialog, widgets  # noqa: E402
from r6_fake import (  # noqa: E402
    CANARY, LOCKED, WHAT, Asks, Launcher, canary_listed, fix_button, password, settle, wait,
)
from test_r6_read_again import top  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401

CHECKPOINT = "20261224-101500-0a1b2c"
ROW = {"id": CHECKPOINT, "created": "2026-12-24T10:15:00Z", "kind": "manual", "files": 3, "bytes": 10, "roots": []}


@pytest.fixture(autouse=True)
def canaries():
    canary_pause.ANSWERED.clear()
    canary_pause.SEEN.clear()
    canary_pause.MET.clear()
    yield
    canary_pause.ANSWERED.clear()
    canary_pause.SEEN.clear()
    canary_pause.MET.clear()


def checkpoint_answers(host, words):
    if words[:2] == ("checkpoint", "list"):
        return 0, json.dumps([ROW]), ""
    if words[:2] == ("checkpoint", "restore"):
        return 0, json.dumps({"counts": {"changed": 1, "added": 0, "deleted": 0}, "roots": [], "before": "cp-before"}), ""
    return None


def restore(top, qapp, host, state, launcher):  # noqa: F811
    dialog = checkpoints_dialog.CheckpointsDialog(top.page, top.sai, "web1", host=host, running=True, owner=top.page,
                                                  state=state)
    dialog.show()
    assert wait(qapp, lambda: not dialog.busy and dialog.table.rowCount() == 1)
    dialog.table.selectRow(0)
    settle(qapp)
    QTest.mouseClick(dialog.restore_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: any(said[:1] == ("checkpoint",) and "--yes" in said for _, said in launcher.asked)
                and not dialog.busy), dialog.status.text()
    settle(qapp)
    return dialog


@pytest.mark.parametrize("host", ["local", "h1"])
def test_checkpoints_restore_of_a_paused_start_says_so_and_neither_pauses_nor_resumes(top, qapp, monkeypatch, host):  # noqa: F811
    """F4: "web1 runs: it is paused while the restore runs … and resumed after it" for a start that is paused."""
    launcher = Launcher(monkeypatch, top.sai, {}, answer=checkpoint_answers)
    asks = Asks(monkeypatch, checkpoints_dialog)
    canary_listed(host)
    dialog = restore(top, qapp, host, "paused", launcher)
    (question,) = asks.of("checkpoint-restore")
    assert "web1 runs" not in question and "resumed after it" not in question
    assert "web1 is paused" in question and "stays paused" in question
    assert not launcher.sent("pause") and not launcher.sent("resume") and not launcher.sent("canaries", "resume")
    assert "restored" in dialog.status.text()
    assert asks.of("canary-resume") == [], "nothing resumes it: nothing to ask"


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize("mode", ["canary", "canary-was"])
def test_checkpoints_restore_whose_resume_a_canary_refuses_is_the_canarys_dialog(top, qapp, monkeypatch, host, yes,  # noqa: F811
                                                                                 mode):
    """F4: the plain resume after the restore was refused for a canary - only logged, "restored" said, the start
    left paused with no button. Round 7 (MODE canary-was): the same for the refusal of a start that carries the
    canary's mark from before it stopped ("was paused by a canary"): the same dialog, the same way on."""
    launcher = Launcher(monkeypatch, top.sai, {host: mode}, answer=checkpoint_answers,
                        refuses=lambda host_, said: said[:1] == ("resume",))
    asks = Asks(monkeypatch, checkpoints_dialog, canary=yes)
    dialog = restore(top, qapp, host, "running", launcher)
    assert wait(qapp, lambda: asks.of("canary-resume")), dialog.status.text()
    (question,) = asks.of("canary-resume")
    assert WHAT in question
    assert "web1 runs" in asks.of("checkpoint-restore")[0]
    assert launcher.sent("pause", host=host) and len(launcher.sent("resume", host=host)) == 1
    settle(qapp, 0.2)
    if yes:
        assert wait(qapp, lambda: launcher.sent("canaries", "resume", host=host))
        assert [at for at, _ in launcher.sent("canaries", "resume")] == [host]
        assert wait(qapp, lambda: "runs again" in dialog.status.text()), dialog.status.text()
    else:
        assert not launcher.sent("canaries", "resume")
        assert "paused" in dialog.status.text() and "restored" in dialog.status.text()
    assert "canaries resume" not in dialog.status.text() and "your answer alone" not in dialog.status.text()


@pytest.mark.parametrize("host", ["local", "h1"])
def test_checkpoints_restore_whose_resume_fails_shows_it_with_its_fix(top, qapp, monkeypatch, host):  # noqa: F811
    launcher = Launcher(monkeypatch, top.sai, {host: "locked"}, answer=checkpoint_answers,
                        refuses=lambda host_, said: said[:1] == ("resume",))
    Asks(monkeypatch, checkpoints_dialog)
    password(monkeypatch)
    dialog = restore(top, qapp, host, "running", launcher)
    assert wait(qapp, lambda: "not resumed" in dialog.status.text()), dialog.status.text()
    assert "restored" in dialog.status.text() and "secrets are locked" in dialog.status.text()
    (unlock,) = fix_button(dialog)
    QTest.mouseClick(unlock, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("resume", host=host)) == 2), "the resume did not run again"
    assert [at for at, _ in launcher.sent("secrets", "unlock")] == [host]
    assert wait(qapp, lambda: "not resumed" not in dialog.status.text()), dialog.status.text()


# -- the browser window (F5) ------------------------------------------------------------------------------------------

from sandbox_ai_app import vnc_view  # noqa: E402
from r6_fake import BLOCK, REFUSED  # noqa: E402


class Forward:
    """A stand-in for browser_forward.Forward: the browser is on HOST; nothing is forwarded in these tests."""

    def __init__(self, sai, host, local):
        self.sai, self.host, self.local = sai, host, local

    def check(self):
        return "wait", "Waiting for the browser's display on h1…"

    def remake(self):
        return None

    def release(self):
        return None


@pytest.fixture
def panel_of(top, tmp_path, qapp):  # noqa: F811
    made = []

    def make(host):
        path = str(tmp_path / "none" / "vnc.sock")
        panel = vnc_view.BrowserPanel("Browser: web1", path, "both", name="web1", kind="chromium",
                                      forward=None if host == "local" else Forward(top.sai, host, path))
        panel.sai = top.sai
        top.page.layout().addWidget(panel)
        made.append(panel)
        settle(qapp)
        panel.timer.stop()
        panel.on_failed("Its browser does not run: it ended.")
        panel.offer_start_again()
        return panel
    yield make
    for panel in made:
        panel.shutdown()


def browser_ok(host_, said):
    return (0, json.dumps({"ok": True, "kind": "chromium", "control": "both"}), "") if said[:1] == ("browser",) else None


def browser_refused(host_, said):
    return said[:2] == ("browser", "start") or said[:2] == ("browser", "size")


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("mode", ["locked", "block"])
def test_the_browser_windows_refusal_is_a_notice_with_its_fix_on_the_starts_host(top, qapp, monkeypatch, panel_of,  # noqa: F811
                                                                              host, mode):
    """F5: "Its browser did not start: … sandbox-ai secrets unlock", the block with a literal \\x0a, no button."""
    launcher = Launcher(monkeypatch, top.sai, {host: mode}, refuses=browser_refused, answer=browser_ok)
    Asks(monkeypatch, vnc_view)
    password(monkeypatch)
    panel = panel_of(host)
    QTest.mouseClick(panel.again, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: "did not start" in panel.status.text()), panel.status.text()
    said = panel.status.text()
    assert "\\x0a" not in said and "copy these lines" not in said and "modprobe" not in said
    assert (REFUSED[12:] if mode == "block" else "secrets are locked") in said
    panel.connect_now()  # (what the look for the display does every second: the reason is not overwritten by
    panel.lost("gone")   # "Waiting for the browser's display (it starts)…")
    settle(qapp, 0.2)
    assert panel.status.text() == said and panel.status.isVisible()
    (button,) = fix_button(panel, "own_fix_button")
    assert button.text() == {"locked": "Unlock…",
                             "block": "Run in a terminal" + (" on h1" if host == "h1" else "") + "…"}[mode]
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    if mode == "block":
        launcher.modes[host] = "ok"
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("browser", "start", host=host)) == 2), "not started again after the fix"
    if mode == "locked":
        assert [at for at, _ in launcher.sent("secrets", "unlock")] == [host]
    else:
        assert top.ran == [["ROOT", host, "sudo modprobe tun"]]
    assert wait(qapp, lambda: "did not start" not in panel.status.text())


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize("known", [True, False])
def test_the_browser_windows_start_again_of_a_canary_paused_start_is_the_canarys_dialog(top, qapp, monkeypatch,  # noqa: F811
                                                                                     panel_of, host, yes, known):
    launcher = Launcher(monkeypatch, top.sai, {host: "canary"}, refuses=browser_refused, answer=browser_ok)
    asks = Asks(monkeypatch, vnc_view, canary=yes)
    if known:
        canary_listed(host)
    panel = panel_of(host)
    QTest.mouseClick(panel.again, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: asks.of("canary-resume")), panel.status.text()
    settle(qapp, 0.3)
    (question,) = asks.of("canary-resume")
    assert WHAT in question
    if yes:
        assert wait(qapp, lambda: launcher.sent("browser", "start", host=host)
                    and launcher.asked[-1][1][:2] != ("canaries", "resume"))
        assert [at for at, _ in launcher.sent("canaries", "resume")] == [host]
        assert launcher.asked.index((host, launcher.sent("canaries", "resume")[0][1])) < max(
            at for at, said in enumerate(launcher.asked) if said[1][:2] == ("browser", "start"))
    else:
        assert not launcher.sent("canaries", "resume")
        assert not known or not launcher.sent("browser", "start"), "known as paused: nothing is tried first"
    assert "canaries resume" not in panel.status.text() and "your answer alone" not in panel.status.text()


def test_the_display_size_of_a_hosts_browser_refused_is_a_notice_with_its_fix(top, qapp, monkeypatch, panel_of):  # noqa: F811
    launcher = Launcher(monkeypatch, top.sai, {"h1": "locked"}, refuses=browser_refused, answer=browser_ok)
    password(monkeypatch)
    panel = panel_of("h1")
    panel.size_there((1280, 800))
    assert wait(qapp, lambda: "could not be asked for" in panel.status.text()), panel.status.text()
    (button,) = fix_button(panel, "own_fix_button")
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("browser", "size", host="h1")) == 2), "the size was not asked again"
    assert [at for at, _ in launcher.sent("secrets", "unlock")] == ["h1"]


# -- the restart after an update (F6) ---------------------------------------------------------------------------------

from sandbox_ai_app import update_all_view, updates_view  # noqa: E402


def outdated_panel(top):  # noqa: F811
    panel = updates_view.OutdatedPanel(top.sai, parent=top.page)
    top.page.layout().addWidget(panel)
    return panel


def update_all_dialog(top):  # noqa: F811
    return update_all_view.UpdateAllDialog(top.sai, parent=top.page)


@pytest.mark.parametrize("view", [outdated_panel, update_all_dialog])
@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize("known", [True, False])
def test_the_restart_after_an_update_of_a_canary_paused_start_is_the_canarys_dialog(top, qapp, monkeypatch, view,  # noqa: F811
                                                                                 host, yes, known):
    """F6: `resume --restart web1` went to its host although the list said a canary paused it; the label showed
    the raw refusal with "sandbox-ai canaries resume web1" and no button."""
    launcher = Launcher(monkeypatch, top.sai, {host: "canary"}, refuses=lambda host_, said: said[:1] == ("resume",) and "web1" in said)
    asks = Asks(monkeypatch, canary=yes)
    if known:
        canary_listed(host)
    panel = view(top)
    panel.show()
    settle(qapp, 0.3)
    entry = {"name": "web1", "kind": "session", **({"host": host} if host != "local" else {})}
    panel.pending = [entry, {"name": "other", "kind": "session"}]
    panel.restart_button.show()
    panel.restart_label.show()
    launcher.asked.clear()
    QTest.mouseClick(panel.restart_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: asks.of("canary-resume")), panel.restart_label.text()
    assert wait(qapp, lambda: launcher.sent("resume", "--restart", "other") and "Restarted" in
                panel.restart_label.text()), panel.restart_label.text()
    settle(qapp, 0.3)
    (question,) = asks.of("canary-resume")
    assert ("on h1" in question) == (host == "h1") and "web1" in question
    said = panel.restart_label.text()
    assert "canaries resume" not in said and "your answer alone" not in said, said
    restarts = launcher.sent("resume", "--restart", "web1", host=host)
    if yes:
        assert [at for at, _ in launcher.sent("canaries", "resume")] == [host]
        assert len(restarts) == (1 if known else 2) and "web1" in said.split("Restarted:")[-1], said
    else:
        assert not launcher.sent("canaries", "resume")
        assert len(restarts) == (0 if known else 1), "known as paused by a canary: no restart is sent"
        assert "paused by a canary" in said and "web1" in said, said
    assert "other" in said.split("Restarted:")[-1]
    panel.close()
