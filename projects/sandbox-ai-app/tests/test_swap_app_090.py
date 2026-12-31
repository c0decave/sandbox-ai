"""The swap of a sandbox in the app (0.2.90, `--swap`, `sandbox-ai limits --swap`): the Limits dialog of the Sessions
page and the Operator window, the System monitor's Limits…, the Board's Limits part and the wizard, and a host whose
sandbox-ai has no --swap yet (said with its update, never its parser's usage)."""
import json
import subprocess

import pytest

from sandbox_ai_app import backend
from test_ui import env, window  # noqa: F401 - the app's window, as test_ui_hosts has it

GIB = 1 << 30


def json_runner(calls, answers):
    def run(argv, **kwargs):
        calls.append(argv)
        words = argv[argv.index("--") + 1:] if "--" in argv else argv[3:]
        status, out, err = answers.get(words[0], (0, "", ""))
        return subprocess.CompletedProcess(argv, status, out, err)
    return run


def test_limits_shown_keeps_swap_and_its_use_zero_included():
    answer = {"memory": 8 * GIB, "memory_high": None, "cpus": 2, "pids": 4096, "swap": 0, "swap_used": 0}
    s = backend.SandboxAI(runner=json_runner([], {"limits": (0, json.dumps(answer), "")}))
    shown = s.limits_shown("claude-abc")
    assert shown["swap"] == 0 and shown["swap_used"] == 0  # (0: no swap allowed - a value, not "none")
    old = {"memory": 8 * GIB, "memory_high": None, "cpus": 2, "pids": 4096}  # a sandbox-ai before 0.2.90
    s = backend.SandboxAI(runner=json_runner([], {"limits": (0, json.dumps(old), "")}))
    assert s.limits_shown("claude-abc")["swap"] is None


def test_set_limits_sends_swap_and_checks_another_hosts_sandbox_ai_first(monkeypatch):
    calls = []
    s = backend.SandboxAI(runner=json_runner(calls, {}))
    assert s.set_limits("claude-abc", swap="2g")[0] == 0
    assert calls[-1][3:] == ["limits", "claude-abc", "--swap", "2g"]
    assert s.set_limits("claude-abc", "4g", swap="0")[0] == 0
    assert calls[-1][3:] == ["limits", "claude-abc", "--memory", "4g", "--swap", "0"]
    assert s.set_limits("claude-abc", swap="2g; rm")[0] == 2
    # A host whose `limits --help` has no --swap (before 0.2.90): said as an update to do - nothing sent.
    monkeypatch.setattr(s, "host_command_options", lambda name, *command, fresh=False: {"--memory", "--cpus", "--pids"})
    count = len(calls)
    status, _out, err = s.set_limits("web", swap="2g", host="ct1")
    assert status == 2 and "ct1" in err and "--swap" in err and len(calls) == count
    assert backend.too_old_said(err) is not None, "the warning that shows it offers the update"
    # Without --swap the older host is asked nothing new.
    assert s.set_limits("web", "4g", host="ct1")[0] == 0


def test_raised_limits_counts_swap():
    assert backend.raised_limits({"swap": 0}, {"swap": "1g"}) == ["swap"]
    assert backend.raised_limits({"swap": 4 * GIB}, {"swap": "1g"}) == []
    assert backend.raised_limits({"swap": 4 * GIB}, {"swap": "none"}) == ["swap"]
    assert backend.raised_limits({"swap": None}, {"swap": "1g"}) == []  # (no limit now: any number is less)


def test_the_limits_dialog_has_the_swap(qapp):
    from sandbox_ai_app import ui
    current = {"memory": 8 * GIB, "memory_high": None, "cpus": 2, "pids": None, "swap": 2 * GIB,
               "swap_used": 300 << 20}
    dialog = ui.LimitsDialog(None, "web", current=current)
    assert dialog.swap.text() == "2g" and dialog.values() == ("", "", "") and dialog.swap_value() == ""
    from PySide6.QtWidgets import QLabel
    assert any("300m" in label.text() for label in dialog.findChildren(QLabel)), "the swap in use is said"
    dialog.swap.setText("0")
    assert dialog.swap_value() == "0" and dialog.values() == ("", "", "")
    dialog.swap.setText("")
    assert dialog.cleared() == ["swap"]
    dialog.deleteLater()
    dialog = ui.LimitsDialog(None, "web", current={**current, "swap": 0})
    assert dialog.swap.text() == "0"  # none allowed - shown as 0, not as no limit
    dialog.deleteLater()
    assert ui.limit_texts({"memory": None, "swap": None})["swap"] == ""


def test_the_sessions_dialog_sends_the_swap_only_when_given(window, monkeypatch, wait):
    from PySide6 import QtWidgets
    from sandbox_ai_app import ui, widgets
    page = window.sandboxes
    calls = []
    monkeypatch.setattr(window.sai, "set_limits", lambda *args, **kw: calls.append((args, kw)) or (0, "", ""))

    def dialog_with(swap):
        class Fake:
            def __init__(self, parent, run, host="local", current=None, note=None):
                pass

            def exec(self):
                return QtWidgets.QDialog.DialogCode.Accepted

            def values(self):
                return "", "", ""

            def swap_value(self):
                return swap
        return Fake
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(ui, "LimitsDialog", dialog_with("1g"))
    page.limits_known("ct1", "web", {"memory": 8 * GIB, "swap": 0}, None)
    assert wait(lambda: calls, 15)
    assert calls[-1] == (("web", "", "", ""), {"swap": "1g", "host": "ct1"})
    monkeypatch.setattr(ui, "LimitsDialog", dialog_with(""))
    count = len(calls)
    page.limits_known("local", "claude-abc", {"memory": 8 * GIB}, None)
    assert len(calls) == count, "nothing changed: nothing sent"


def test_the_board_part_and_the_wizard_have_the_swap():
    from sandbox_ai_app import board, guide, labels, live_parts
    assert "--swap" in board.KINDS["limits"].options
    assert "--swap" in [question.key for question in guide.NODE_QUESTIONS["limits"]]
    assert "--swap" in labels.OPTION_LABELS and "--swap" in live_parts.OWN_ROWS
    assert "--swap" in backend.GROUPS["Limits"]
