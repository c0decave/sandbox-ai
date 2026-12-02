"""The Operator window's header names what runs for its sandbox (the user 2026-11-28: everything that runs for a
session must be seen - Cairn at 127.0.0.1:8000 was not): the Sessions page's read of `sandbox-ai session parts`, in
one line under the header; a part that runs and that no option names is marked and the line is in the warning
colour. Offscreen, on the app's window with sandbox-ai's commands answered here (test_operator_window's ops)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import session_components as SC  # noqa: E402
from test_operator_window import ops, running, settle  # noqa: E402,F401
from test_projects import env, window  # noqa: E402,F401 - shared fixtures

COMPONENTS = [
    {"kind": "agent", "name": "claude", "state": "running", "detail": {}, "expected": True},
    {"kind": "proxy", "name": "proxy", "state": "running", "detail": {}, "expected": True},
    {"kind": "cairn", "name": "Cairn", "state": "running", "detail": {"port": "8000"}, "expected": True},
    {"kind": "service", "name": "db", "state": "not running", "detail": {}, "expected": True},
    {"kind": "container", "name": "pod-odd", "state": "running", "detail": {}, "expected": False}]


def test_the_header_names_what_runs_and_marks_what_no_option_names(ops, qapp, wait, monkeypatch):
    asked = []
    monkeypatch.setattr(ops.sai, "session_parts", lambda host, start: asked.append((host, start)) or {
        "start": start, "parts": [], "components": json.loads(json.dumps(COMPONENTS))})
    instance = running(ops)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    assert wait(lambda: asked, 10), "the parts are read for it"
    assert wait(lambda: ops.sandboxes.components.get(("local", instance.key)) is not None, 10)
    operator.show_parts()
    label = operator.parts_label
    assert label.isVisibleTo(operator)
    text = label.text()
    assert text.startswith("Runs: Agent claude, Connection proxy, Cairn :8000") and "db" not in text, text
    assert "⚠ Container pod-odd" in text and label.property("role") == "notice-warn"


def test_summary_of_an_older_sandbox_ai_says_nothing():
    assert SC.summary({"parts": []}) is None and SC.summary(None) is None


def test_the_monitor_pane_has_no_line_that_only_counts_samples(qapp):
    """The user (2026-11-29): lines that only repeat state cost space - the monitor pane's "N samples" is on hover now,
    a line stays only for what the sandbox-ai there warns of."""
    from types import SimpleNamespace
    from sandbox_ai_app import operator_window as OW
    owner = SimpleNamespace(instance=SimpleNamespace(host="local"), sai=None)
    pane = OW.MonitorPane(owner)
    pane.show_row({"spark": [], "sample": {}})
    assert not pane.status.isVisibleTo(pane) and "samples" in pane.toolTip()
    pane.show_row({"spark": [], "sample": {}, "warnings": [{"title": "memory almost full"}]})
    assert pane.status.isVisibleTo(pane) and pane.status.text() == "Warnings: memory almost full"
    pane.show_row(None)
    assert pane.status.isVisibleTo(pane) and "not among what runs" in pane.status.text()
