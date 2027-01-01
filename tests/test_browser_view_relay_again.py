"""macOS (podman machine): the host's relay to the browser's display (browser.start_view_relay) is started with the
browser only. Check 5 (2027-01-01, live: the app on Linux, the session on a Mac host): the relay killed by its PID -
the browser and its container ran on - and the app's view said "QLocalSocket: Remote closed - connecting again…" for
two minutes, then only "QLocalSocket: Remote closed": nothing started the relay again, Reconnect could not either.
`sandbox-ai browser status` (which the view asks after a few failed tries) serves it again when nothing does while
the browser's container runs - and says so."""
import json
from types import SimpleNamespace

import pytest

from test_browser_runtime import B, L, bl, live  # noqa: F401 - the running session "web" and its fixture


def running(podman):
    """PODMAN answering `container inspect` for the browser's container: it runs (or STATUS)."""
    def run(argv, **kwargs):
        args = [str(x) for x in argv[1:]]
        if args[:2] == ["container", "inspect"]:
            return SimpleNamespace(returncode=0, stdout=json.dumps([{"State": {"Status": run.status, "ExitCode": 0}}]),
                                   stderr="")
        return podman(argv, **kwargs)
    run.status = "running"
    return run


@pytest.fixture
def relays(live, monkeypatch):  # noqa: F811
    made = []

    def relay(folder, watched, command, **_):
        made.append((folder, watched, command))
        folder.mkdir(mode=0o700, exist_ok=True)
        (folder / "vnc.sock").write_text("")  # (the start waits for it; a file, no relay answers there)
        return SimpleNamespace(pid=4242)
    monkeypatch.setattr(L, "on_machine", lambda a: True)
    monkeypatch.setattr(B, "start_view_relay", relay)
    monkeypatch.setattr(B, "_launcher", L)
    monkeypatch.setattr(L, "load_browser_module", lambda: B)
    live.make()
    live.start()
    assert len(made) == 1, "the relay is started with the browser"
    return made


def test_status_serves_the_view_again_when_its_relay_ended_while_the_browser_runs(live, relays):  # noqa: F811
    run = running(live.podman)
    result = bl.status("web", run=run)
    assert len(relays) == 2, "the relay is started again"
    folder, watched, command = relays[-1]
    assert folder.name == "session-web.browser-view" and watched[0].name == "session-web.browser-vnc"
    assert command[:5] == ["podman", "exec", "--interactive", "--user=0:0", "agent-session-web-service-browser"]
    assert result["view"] == "served again", result


def test_status_starts_no_relay_for_a_browser_that_does_not_run(live, relays):  # noqa: F811
    run = running(live.podman)
    run.status = "exited"
    result = bl.status("web", run=run)
    assert len(relays) == 1 and result.get("view") is None, result


def test_status_starts_no_relay_off_macos(live, relays, monkeypatch):  # noqa: F811
    monkeypatch.setattr(L, "on_machine", lambda a: False)
    result = bl.status("web", run=running(live.podman))
    assert len(relays) == 1 and result.get("view") is None, result
