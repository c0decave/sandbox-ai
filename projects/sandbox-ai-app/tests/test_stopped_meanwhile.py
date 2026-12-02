"""The app's read of a session that stopped meanwhile is no failure (user's app.log 2026-11-27: the app asked a host
for the devices of a session that had just stopped and logged "failed after 0.20 s ... ValueError"): a refusal
"NAME is stopped: ... listed while it runs" is logged as what it is (INFO: it stopped meanwhile) and the list is
read again - in the one place every background call ends (widgets.ended_log), with sandbox-ai answering as it does
(a fake host_run with its real words)."""
import pytest

pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import applog, backend, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests

STOPPED = ("q1 is stopped: its devices are listed while it runs; it starts again with: sandbox-ai resume q1")


def test_a_read_of_a_start_that_stopped_meanwhile_is_no_failure(qapp, monkeypatch):
    logged, refreshed = [], []
    monkeypatch.setattr(applog, "log", lambda level, where, message: logged.append((level, where, message)))
    monkeypatch.setattr(applog, "changed", lambda key, level, where, message, quiet=None:
                        logged.append((level, where, message)))
    monkeypatch.setattr(widgets, "stopped_meanwhile_hooks", [lambda: refreshed.append(True)])
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120: (1, "", f"sandbox-ai devices: {STOPPED}\n"))
    errors = []
    try:
        sai.host_devices_added("local", "claude-1a2b3c4d")
    except ValueError as exc:
        errors.append(exc)
    assert errors and "is stopped" in str(errors[0])
    widgets.ended_log("the devices of q1", False, 0.2, errors[0])
    assert any(level == "INFO" and "it stopped meanwhile" in message for level, _, message in logged), logged
    assert not any("failed after" in message for _, _, message in logged)
    assert refreshed == [True]  # the list is read again
    # any other failure is still one
    logged.clear()
    widgets.ended_log("the devices of q1", False, 0.2, ValueError("Podman does not answer"))
    assert any("failed after" in message for _, _, message in logged) and refreshed == [True]


def test_a_hook_of_a_page_that_is_gone_is_dropped(monkeypatch):
    monkeypatch.setattr(applog, "log", lambda *a: None)

    def gone():
        raise RuntimeError("Internal C++ object already deleted")
    hooks = [gone]
    monkeypatch.setattr(widgets, "stopped_meanwhile_hooks", hooks)
    widgets.ended_log("x", False, 0.1, ValueError("q1 does not run now (orphaned; see sandbox-ai list)"))
    assert hooks == []


def test_a_stopped_starts_row_says_why_it_ended(window):
    """Sandboxes & sessions: a stopped start's State says why it ended in a few words (list --json "ended_by"), its
    tooltip the evidence and sandbox-ai why NAME; the agent's own end and a stop are no news there."""
    page = window.sandboxes

    def stopped(name, **record):
        return backend.Instance("session", f"session:{name}", name, run=None, session=name, agent="claude",
                                state="stopped", record=record)
    row = page.start_row(stopped("c1", ended_by="signal",
                                 ended_evidence="the sandbox's agent was ended by SIGTERM (exit status 143)"))
    assert row["cells"][6] == "stopped: ended by a signal"
    assert "Why it ended: the sandbox's agent was ended by SIGTERM (exit status 143). More: sandbox-ai why c1" in \
        row["tip"]
    assert page.start_row(stopped("c2", ended_by="agent-exit", ended_evidence="x"))["cells"][6] == "stopped"
    assert page.start_row(stopped("c3"))["cells"][6] == "stopped"


def test_the_re_read_reaches_a_living_page_and_never_keeps_a_closed_one(monkeypatch):
    """The Sessions page registers itself weakly (widgets.on_stopped_meanwhile): a stop found meanwhile re-reads a page
    that lives; a page that is gone is neither called nor kept - a module list holding the page kept every closed
    window and its backend alive (test_performance.test_a_closed_window_goes_entirely)."""
    import gc
    import weakref
    monkeypatch.setattr(applog, "log", lambda *a: None)
    monkeypatch.setattr(widgets, "stopped_meanwhile_hooks", [])

    class Page:
        def __init__(self):
            self.sai, self.reads = backend.SandboxAI(), []

        def stopped_meanwhile(self):
            self.reads.append(True)
    living, closed = Page(), Page()
    widgets.on_stopped_meanwhile(living.stopped_meanwhile)
    widgets.on_stopped_meanwhile(closed.stopped_meanwhile)
    gone_page, gone_sai = weakref.ref(closed), weakref.ref(closed.sai)
    reads_of_closed = closed.reads
    del closed
    gc.collect()
    assert gone_page() is None and gone_sai() is None  # the hook did not keep it (or its backend)
    widgets.ended_log("the devices of q1", False, 0.2, ValueError(STOPPED))
    assert living.reads == [True] and reads_of_closed == []
    assert len(widgets.stopped_meanwhile_hooks) == 1  # the dead one was dropped


def test_the_sessions_page_registers_weakly(window):
    """The window's Sessions page is registered by a weak reference to its own method, which re-reads its list."""
    import weakref
    page = window.sandboxes
    mine = [hook for hook in widgets.stopped_meanwhile_hooks
            if isinstance(hook, weakref.WeakMethod) and hook() is not None and hook().__self__ is page]
    assert len(mine) == 1
    asked = []
    page.refresh_soon = lambda again=False: asked.append(again)
    page.stopped_meanwhile()
    assert asked == [True]
