"""Logging review 0.2.88, the app's side: a fix plan that cannot be read leaves a line in app.log (it went on without
it, unsaid)."""
import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import applog, fix_step  # noqa: E402


def test_a_fix_plan_that_cannot_be_read_is_logged(monkeypatch):
    entries = []
    monkeypatch.setattr(applog, "_listeners", [])
    monkeypatch.setattr(applog, "_changes", {})
    applog.add_listener(lambda entry: entries.append((entry["level"], entry["where"], entry["message"])))

    def read():
        raise OSError("ssh: connect to host h1 port 22: Connection refused")
    assert fix_step.fixes_of(None, "h1", read)[1].endswith("ssh: connect to host h1 port 22: Connection refused")
    assert ("INFO", "fix_step", "the fix plan on h1 could not be read (the start goes on without it): OSError: ssh: "
                                "connect to host h1 port 22: Connection refused") in entries
