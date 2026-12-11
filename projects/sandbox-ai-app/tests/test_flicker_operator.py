"""The Operator window (one window for one sandbox: its panes of a terminal, the agent, the network, the questions, the
monitor...) is still while its panes poll (user 2026-12-10: "bitte alle windows in-depth nach flickers prüfen"; the
other windows: tests/test_flicker.py)."""
import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from flicker_probe import Calls, Probe, describe, fast_timers, settle, sizes_over  # noqa: E402
from test_operator_window import ops, running  # noqa: E402,F401 - an Operator window of a running sandbox
from test_projects import env, window  # noqa: E402,F401 - shared fixtures


def test_the_operator_window_is_still_while_it_polls(ops, monkeypatch, wait):  # noqa: F811
    """One window for one sandbox: its panes (terminal, agent, network, approvals, monitor...) polled."""
    fast_timers(monkeypatch)
    calls = Calls(monkeypatch)
    operator = ops.open_operator(running(ops))
    settle(1200)
    with Probe() as probe, calls:
        sizes = sizes_over(operator, 1800)
    found = {("the window's size", "changes"): len(sizes["size"])} if len(sizes["size"]) > 1 else {}
    found.update({(place, kind): number for (place, kind), number in probe.churn(operator).items()})
    found.update({(place, method): number for (method, place), number in calls.of(operator).items()})
    assert not found, "the operator window does not keep still:\n" + describe(found)
