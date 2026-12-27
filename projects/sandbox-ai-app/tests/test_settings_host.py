"""Settings for another host (0.2.87): the dialog's host chooser shows and saves the sandbox-ai defaults of a host of
sandbox-ai hosts (`defaults show --json`, `defaults set KEY JSON`, `defaults unset KEY` there), every key the dialog
has - this machine's defaults file is never touched for it. Offscreen."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, defaults_on_host, settings, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def sai(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    sai = backend.SandboxAI()
    sai.there = {"redact_activity": True, "safeguard_mute": ["secret-send"], "keep_at_stop": "save"}
    sai.calls = []

    def host_run(name, *args, timeout=None, input=None, limit=None):
        sai.calls.append((name, *args))
        if args[:2] == ("defaults", "show"):
            return 0, json.dumps({"path": "/home/far/.config/sandbox-ai/defaults.json", "values": sai.there}), ""
        if args[:2] == ("defaults", "set"):
            if args[2] == "ask_timeout" and json.loads(args[3]) == 7:
                return 1, "", "error: ask_timeout is 10 to 3600"
            sai.there[args[2]] = json.loads(args[3])
            return 0, "", ""
        if args[:2] == ("defaults", "unset"):
            sai.there.pop(args[2], None)
            return 0, "", ""
        return 1, "", "unexpected"
    monkeypatch.setattr(sai, "host_run", host_run)
    return sai


def far(sai):
    """The dialog for the host far, its defaults read first (as the window does, in the background)."""
    return settings.SettingsDialog(sai, host="far", loaded=defaults_on_host.load(sai, "far"))


def test_the_dialog_shows_and_saves_the_defaults_of_the_host(qapp, sai, wait):
    dialog = far(sai)
    assert dialog.host == "far" and "far" in dialog.windowTitle()
    box = dialog.fields["redact_activity"]
    assert box.isChecked()  # the host's value, not this machine's
    assert dialog.sai.muted_safeguards() == {"secret-send"} and dialog.sai.keep_at_stop() == "save"
    box.setChecked(False)
    dialog.fields["hide_secrets"].setChecked(True)
    assert wait(lambda: ("far", "defaults", "set", "hide_secrets", "true") in sai.calls)  # (sent in the background)
    assert sai.calls[-2:] == [("far", "defaults", "unset", "redact_activity"),
                              ("far", "defaults", "set", "hide_secrets", "true")]  # one after another, in order
    assert "redact_activity" not in sai.there
    assert dialog.sai.sandbox_defaults()[0]["hide_secrets"] is True  # (what was saved, without asking the host again)
    assert not sai.sandbox_defaults_file().exists()  # this machine's file: untouched
    assert "/home/far/" in str(dialog.sai.sandbox_defaults_file())
    dialog.deleteLater()


def test_what_the_host_refuses_is_said_and_not_kept(qapp, sai, monkeypatch, wait):
    said = []
    monkeypatch.setattr(settings, "warn", lambda _parent, title, text, **_kw: said.append(text))
    dialog = far(sai)
    dialog.sai.save_sandbox_default("ask_timeout", 7)  # (never waits for the host: the window stays usable)
    assert wait(lambda: said) and "10 to 3600" in said[0] and "far" in said[0]
    assert "ask_timeout" not in dialog.sai.sandbox_defaults()[0]
    dialog.deleteLater()


def test_a_host_that_does_not_answer_disables_its_defaults(qapp, sai, monkeypatch):
    monkeypatch.setattr(sai, "host_run", lambda *a, **k: (255, "", "ssh: connect to host far: timed out"))
    dialog = far(sai)
    assert not dialog.fields["redact_activity"].isEnabled()
    assert "timed out" in dialog.sai.sandbox_defaults()[1]
    dialog.deleteLater()


def test_choosing_another_host_asks_for_the_dialog_of_that_host(qapp, sai, monkeypatch, wait):
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "far", "ssh": "me@far"}])
    dialog = settings.SettingsDialog(sai)
    assert dialog.host == "local" and dialog.hosts.host() == "local" and dialog.next_host is None
    dialog.hosts.set_host("far")
    assert dialog.next_host is None  # (its defaults are read in the background first)
    assert wait(lambda: dialog.next_host == "far")  # (the window opens the dialog anew for it, on the same tab)
    assert dialog.next_loaded[0]["keep_at_stop"] == "save" and dialog.next_loaded[2] is None
    there = settings.SettingsDialog(sai, host="far", loaded=dialog.next_loaded)
    assert there.hosts.host() == "far" and there.next_host is None
    for one in (dialog, there):
        one.deleteLater()
