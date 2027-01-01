"""New limits kept for later starts in the app (0.2.92, `sandbox-ai limits RUN ... --keep`; user 2026-12-31): the
Limits dialog - also the one Raise limit… of the load warnings opens - has "Keep for later starts", checked by
default where the run has a kept start (its sandbox-ai says so in `limits --show --json`: "keep"), greyed out where
not; the System monitor's Raise of a warning that suggests --keep sends it; a host whose sandbox-ai has no --keep
yet is said with its update, nothing sent."""
import json
import subprocess

from sandbox_ai_app import backend, load_marks
from test_ui import env, window  # noqa: F401 - the app's window, as test_ui_hosts has it

GIB = 1 << 30


def json_runner(calls, answers):
    def run(argv, **kwargs):
        calls.append(argv)
        words = argv[argv.index("--") + 1:] if "--" in argv else argv[3:]
        status, out, err = answers.get(words[0], (0, "", ""))
        return subprocess.CompletedProcess(argv, status, out, err)
    return run


def test_limits_shown_says_whether_it_can_keep_and_what_is_kept():
    answer = {"memory": 8 * GIB, "memory_high": None, "cpus": 2, "pids": 4096, "swap": None, "swap_used": None,
              "keep": True, "kept": {"memory": "12g", "evil": "x", "cpus": "2; rm"}}
    s = backend.SandboxAI(runner=json_runner([], {"limits": (0, json.dumps(answer), "")}))
    shown = s.limits_shown("claude-abc")
    assert shown["keep"] is True and shown["kept"] == {"memory": "12g"}  # (checked as data)
    old = {"memory": 8 * GIB, "memory_high": None, "cpus": 2, "pids": 4096}  # a sandbox-ai before 0.2.92
    s = backend.SandboxAI(runner=json_runner([], {"limits": (0, json.dumps(old), "")}))
    assert s.limits_shown("claude-abc")["keep"] is None


def test_set_limits_sends_keep_and_checks_another_hosts_sandbox_ai_first(monkeypatch):
    calls = []
    s = backend.SandboxAI(runner=json_runner(calls, {}))
    assert s.set_limits("claude-abc", "12g", keep=True)[0] == 0
    assert calls[-1][3:] == ["limits", "claude-abc", "--memory", "12g", "--keep"]
    assert s.set_limits("claude-abc", "12g")[0] == 0 and "--keep" not in calls[-1]
    monkeypatch.setattr(s, "host_command_options", lambda name, *command, fresh=False: {"--memory", "--swap"})
    count = len(calls)
    status, _out, err = s.set_limits("web", "12g", host="ct1", keep=True)
    assert status == 2 and "--keep" in err and len(calls) == count
    assert backend.too_old_said(err) is not None, "the warning that shows it offers the update"


def test_the_limits_dialog_keeps_for_later_starts_by_default(qapp):
    from sandbox_ai_app import ui
    current = {"memory": 8 * GIB, "memory_high": None, "cpus": 2, "pids": None, "swap": None, "swap_used": None,
               "keep": True, "kept": {}}
    dialog = ui.LimitsDialog(None, "web", current=current, suggested={"memory": "12g"})
    assert dialog.keep.isChecked() and dialog.keep.isEnabled() and dialog.keep_value() is True
    assert dialog.values() == ("12g", "", "")
    dialog.keep.setChecked(False)
    assert dialog.keep_value() is False
    dialog.deleteLater()
    # no kept start (a task, --no-keep), or a host's older sandbox-ai: greyed out, never sent
    for shown in ({**current, "keep": False}, {**current, "keep": None}):
        dialog = ui.LimitsDialog(None, "web", host="ct1", current=shown)
        assert not dialog.keep.isEnabled() and dialog.keep_value() is False
        dialog.deleteLater()


def test_the_sessions_dialog_sends_keep(window, monkeypatch, wait):
    from PySide6 import QtWidgets
    from sandbox_ai_app import ui, widgets
    page = window.sandboxes
    calls = []
    monkeypatch.setattr(window.sai, "set_limits", lambda *args, **kw: calls.append((args, kw)) or (0, "", ""))

    def dialog_with(keep):
        class Fake:
            def __init__(self, parent, run, host="local", current=None, note=None, suggested=None):
                pass

            def exec(self):
                return QtWidgets.QDialog.DialogCode.Accepted

            def values(self):
                return "12g", "", ""

            def keep_value(self):
                return keep
        return Fake
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(ui, "LimitsDialog", dialog_with(True))
    page.limits_known("local", "claude-abc", {"memory": 8 * GIB, "keep": True}, None)
    assert wait(lambda: calls, 15)
    assert calls[-1] == (("claude-abc", "12g", "", ""), {"keep": True})
    monkeypatch.setattr(ui, "LimitsDialog", dialog_with(False))
    page.limits_known("local", "claude-abc", {"memory": 8 * GIB, "keep": True}, None)
    assert wait(lambda: len(calls) == 2, 15)
    assert calls[-1] == (("claude-abc", "12g", "", ""), {})


def test_a_warning_that_suggests_keep_is_read_and_its_values_suggested():
    record = {"load": [{"resource": "memory", "level": "warning", "percent": 90, "limit": 8 * GIB,
                        "argv": ["limits", "claude-abc", "--memory", "12g", "--keep"]},
                       {"resource": "cpu", "level": "warning", "percent": 90, "limit": 2,
                        "argv": ["limits", "claude-abc", "--cpus", "4", "--rm"]}]}
    load = load_marks.load_of(record)
    assert load[0]["argv"][-1] == "--keep" and load[1]["argv"] is None  # (only --keep after the value)
    assert load_marks.suggested(load) == {"memory": "12g"}
