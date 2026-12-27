"""Settings of a host whose defaults could not be read (dead-end audit r5 S3): every field was greyed without a
word, and two tabs said "Every start fails on this: h1: …" - a failed read is no failing start. Now the cause stands
above the tabs, on every tab, with its fix (Unlock…, Update…, the SSH fix) and Try again; the fix done, the
defaults are read again and the dialog is shown anew; every greyed field's tooltip has the reason. Offscreen."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QAbstractSpinBox, QComboBox, QLabel, QLineEdit, QPushButton,
)

from sandbox_ai_app import (  # noqa: E402
    backend, defaults_on_host, ran, settings, unlock_offer, update_offer, widgets,
)

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

SAID = {  # what the real launcher answers, with its exit status
    "locked": (1, "", "sandbox-ai: the secrets are locked (encrypted with the primary password): "
                      "sandbox-ai secrets unlock"),
    "too-old": (2, "", "sandbox-ai: unknown command 'defaults'; see sandbox-ai --help"),
    "silent": (255, "", "ssh: connect to host h1 port 22: Connection timed out"),
}


@pytest.fixture
def sai(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    sai = backend.SandboxAI()
    sai.says, sai.calls = SAID["locked"], []

    def host_run_raw(name, *args, timeout=None, input=None, limit=None):
        sai.calls.append((name, *args))
        return ran.note(name, sai.says)  # (as SandboxAI.call notes every answer with its host)
    monkeypatch.setattr(sai, "host_run_raw", host_run_raw)  # (below host_run: what it makes of the answer is real)
    return sai


def unread(sai, kind):
    sai.says = SAID[kind]
    dialog = settings.SettingsDialog(sai, host="h1", loaded=defaults_on_host.load(sai, "h1"))
    dialog.show()
    return dialog


def buttons(dialog):
    return {b.text(): b for b in dialog.findChildren(QPushButton)
            if b.parentWidget() is dialog and b.isVisibleTo(dialog)}


@pytest.mark.parametrize("kind", sorted(SAID))
def test_the_cause_stands_above_the_tabs_and_no_start_is_said_to_fail(qapp, sai, kind):
    dialog = unread(sai, kind)
    notice = dialog.unread
    assert notice.isVisibleTo(dialog) and notice.parentWidget() is dialog  # above the tabs: on every tab
    assert dialog.layout().indexOf(dialog.unread_row) < dialog.layout().indexOf(dialog.tabs)
    assert "h1" in notice.text() and "could not be read" in notice.text()
    said = " ".join(label.text() for label in dialog.findChildren(QLabel))
    assert "Every start fails" not in said
    assert "Try again" in buttons(dialog)
    dialog.deleteLater()


def test_a_dialog_that_was_read_has_no_such_line(qapp, sai):
    sai.says = (0, '{"path": "/x/defaults.json", "values": {}}', "")
    dialog = settings.SettingsDialog(sai, host="h1", loaded=defaults_on_host.load(sai, "h1"))
    assert getattr(dialog, "unread", None) is None
    local = settings.SettingsDialog(sai)
    assert getattr(local, "unread", None) is None
    dialog.deleteLater(), local.deleteLater()


@pytest.mark.parametrize("kind", sorted(SAID))
def test_every_greyed_field_says_why(qapp, sai, kind):
    dialog = unread(sai, kind)
    silent = [f"{type(w).__name__} {w.objectName() or getattr(w, 'text', lambda: '')()}"
              for kind_ in (QAbstractButton, QComboBox, QLineEdit, QAbstractSpinBox)
              for w in dialog.findChildren(kind_)
              if not w.isEnabled() and (w.parentWidget() is None or w.parentWidget().isEnabled())
              and not w.toolTip().strip()]
    assert not silent, silent
    assert "h1" in dialog.fields["redact_activity"].toolTip()
    dialog.deleteLater()


def read_again(dialog, sai, wait):
    assert wait(lambda: dialog.next_host == "h1")
    assert dialog.next_loaded[2] is None and dialog.next_loaded[0] == {"hide_secrets": True}
    assert dialog.result() == dialog.DialogCode.Accepted  # (the window opens it anew: ui_window_chrome)


def test_unlock_runs_on_that_host_and_the_defaults_are_read_again(qapp, sai, monkeypatch, wait):
    dialog, asked = unread(sai, "locked"), []

    def offer(parent, sai_, host, then=None, **more):
        asked.append(host)
        sai.says = (0, '{"path": "/x/defaults.json", "values": {"hide_secrets": true}}', "")
        then()
    monkeypatch.setattr(unlock_offer, "offer", offer)
    QTest.mouseClick(buttons(dialog)["Unlock…"], Qt.MouseButton.LeftButton)
    assert asked == ["h1"]
    read_again(dialog, sai, wait)
    dialog.deleteLater()


def test_update_runs_on_that_host_and_the_defaults_are_read_again(qapp, sai, monkeypatch, wait):
    dialog, asked = unread(sai, "too-old"), []

    def run(widget, sai_, host, then=None, *more, **named):
        asked.append(host)
        sai.says = (0, '{"path": "/x/defaults.json", "values": {"hide_secrets": true}}', "")
        then()
    monkeypatch.setattr(update_offer, "run", run)
    update = [b for text, b in buttons(dialog).items() if "Update" in text]
    assert update, sorted(buttons(dialog))
    QTest.mouseClick(update[0], Qt.MouseButton.LeftButton)
    assert asked == ["h1"]
    read_again(dialog, sai, wait)
    dialog.deleteLater()


def test_try_again_reads_the_defaults_again(qapp, sai, wait):
    dialog = unread(sai, "silent")
    sai.says = (0, '{"path": "/x/defaults.json", "values": {"hide_secrets": true}}', "")
    QTest.mouseClick(buttons(dialog)["Try again"], Qt.MouseButton.LeftButton)
    read_again(dialog, sai, wait)
    dialog.deleteLater()


def test_a_read_that_fails_again_says_the_new_cause_in_place(qapp, sai, wait):
    dialog = unread(sai, "silent")
    sai.says = SAID["locked"]
    QTest.mouseClick(buttons(dialog)["Try again"], Qt.MouseButton.LeftButton)
    assert wait(lambda: "locked" in dialog.unread.text())
    assert dialog.next_host is None and "Unlock…" in buttons(dialog)
    dialog.deleteLater()
