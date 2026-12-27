"""Review 2026-12-21 r3 M2: the desktop app (started from the desktop) and a launcher (started from a terminal whose
~/.bashrc exports XDG_STATE_HOME) disagreed where the watchers' heartbeats are: the launcher showed its own boxes
for every question the open app was asking. Whoever writes or reads a heartbeat finds it, with or without
XDG_STATE_HOME."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("approvals_watchers_test", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)


@pytest.mark.parametrize("writer, reader", [(True, False), (False, True)])
def test_a_heartbeat_is_seen_whatever_xdg_state_home_says(tmp_path, monkeypatch, writer, reader):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    state = tmp_path / "state"
    (monkeypatch.setenv("XDG_STATE_HOME", str(state)) if writer else monkeypatch.delenv("XDG_STATE_HOME", raising=False))
    ap.heartbeat("app")
    (monkeypatch.setenv("XDG_STATE_HOME", str(state)) if reader else monkeypatch.delenv("XDG_STATE_HOME", raising=False))
    assert ap.watched()
    ap.end_heartbeat()
    assert not ap.watched()


def test_the_app_watching_this_host_over_ssh_holds_its_launchers_notifications(tmp_path, monkeypatch):
    """r3 L7: `approvals watch --json` (the app's long poll over SSH) keeps a heartbeat on that host while the app
    asks; it goes stale when the app stops asking."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setattr(ap, "listed", lambda state, ended=True: [])
    assert not ap.watched()
    assert ap.main(["watch", "--json", "--timeout", "1"], out=lambda line: None) == 0
    assert ap.watched()
    assert not ap.watched(now=ap.time.time() + ap.WATCHER_STALE + 1)
    assert ap.main(["list", "--json"], out=lambda line: None) == 0
