"""User 2026-12-30: warnings when a sandbox keeps working at its limits (memory, swap, CPU at 80 % or more for most of
the last 10 minutes; `sandbox-ai list --json` "load"). The Sessions page's row says ", at limit: memory 97 %" (red at
95 %, the warning colour else) with what and how in its tooltip, the right click offers Raise limit… - the Limits
dialog with the suggested value filled in, the human chooses - on the session's host (here another: remote parity);
a terminal tab of it says so in its tooltip; the System monitor names the warning and raises a swap limit too.
Quiet when nothing is at a limit."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, load_marks as LM, widgets  # noqa: E402
from test_remote_parity import MADE, SESSION, cleaned, env, sai, sandboxes, synchronous  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
GIB = 1 << 30
RUN = "wild-dromouse"
LOAD = [{"resource": "memory", "level": "critical", "percent": 97.0, "limit": 8 * GIB, "since": 1_800_000_000,
         "argv": ["limits", "claude-abc", "--memory", "12g"], "text": "t", "advice": "a"},
        {"resource": "cpu", "level": "warning", "percent": 86.0, "limit": 2.0, "since": 1_800_000_000,
         "argv": ["limits", "claude-abc", "--cpus", "4"], "text": "t", "advice": "a"}]


def test_the_load_of_a_record_is_read_as_data():
    assert [entry["resource"] for entry in LM.load_of({"load": LOAD})] == ["memory", "cpu"]
    assert LM.load_of({"load": [{"resource": "disk", "percent": 99}, "x", {"resource": "cpu", "percent": "9"}]}) == []
    assert LM.load_of({}) == [] and LM.load_of(None) == [] and LM.load_of({"load": "x"}) == []
    assert LM.state_words(LM.load_of({"load": LOAD})) == "memory 97 %, CPU 86 %"
    assert LM.level(LM.load_of({"load": LOAD})) == "bad" and LM.level(LOAD[1:]) == "warn" and LM.level([]) is None
    assert LM.suggested(LOAD) == {"memory": "12g", "cpus": "4"}
    assert LM.suggested([{**LOAD[0], "argv": ["limits", "x", "--memory", "12g; rm"]}]) == {}
    tip = LM.tip(LOAD, "web")
    assert "web works at 97 % of its memory limit (8.0 GiB)" in tip and "Raise limit…" in tip


def test_the_row_says_at_limit_in_red_at_95_percent(sandboxes):
    page, instance = sandboxes
    instance.record = {**SESSION, "load": LOAD}
    row = page.start_row(instance)
    assert "at limit: memory 97 %, CPU 86 %" in row["cells"][6]
    assert row["color"] == "bad" and "Raise limit…" in row["tip"]
    instance.record = {**SESSION, "load": LOAD[1:]}
    assert page.start_row(instance)["color"] == "warn"
    instance.record = dict(SESSION)
    row = page.start_row(instance)
    assert "at limit" not in row["cells"][6] and "Raise limit" not in (row["tip"] or "")


def entries_of(page):
    found = []
    for entry in page.table.menu_entries():
        found += entry.entries if isinstance(entry, widgets.MenuGroup) else [entry]
    return found


def test_raise_limit_opens_the_limits_dialog_filled_with_the_suggestion_on_its_host(sandboxes, monkeypatch):
    page, instance = sandboxes
    instance.record = {**SESSION, "load": LOAD}
    [entry] = [e for e in entries_of(page) if isinstance(e, tuple) and e[0] == "Raise limit…"]
    asked = []
    monkeypatch.setattr(page, "limits", lambda target=None, suggested=None: asked.append((target, suggested)))
    entry[3]()
    assert asked == [(("ct1", RUN), {"memory": "12g", "cpus": "4"})]
    instance.record = dict(SESSION)
    assert not [e for e in entries_of(page) if isinstance(e, tuple) and e[0] == "Raise limit…"]


def test_the_limits_dialog_takes_the_suggestion_as_a_change(qapp):
    from sandbox_ai_app import ui
    current = {"memory": 8 * GIB, "memory_high": None, "cpus": 2, "pids": 4096, "swap": 8 * GIB}
    dialog = ui.LimitsDialog(None, "web", current=current, suggested={"memory": "12g", "swap": "3g"})
    assert dialog.memory.text() == "12g" and dialog.values() == ("12g", "", "") and dialog.swap_value() == "3g"
    dialog.deleteLater()


def test_the_monitor_names_the_load_warnings_and_raises_a_swap_limit_too(sai, monkeypatch):
    from sandbox_ai_app import monitor_page
    for kind in ("load-memory", "load-swap", "load-cpu", "load-memory-95", "load-swap-95", "load-cpu-95"):
        assert kind in monitor_page.WARNING_TITLES
    warning = {"kind": "load-swap-95", "argv": ["limits", "claude-abc", "--swap", "3g"],
               "values": {"percent": 97.0, "limit": 2 * GIB, "seconds": 540, "window": 600}}
    what, advice = monitor_page.warning_texts(warning, "web")
    assert what == "web works at 97 % of its swap limit (2.0 GiB) for 9 of the last 10 minutes"
    assert "3g" in advice


class View(QtWidgets.QWidget):
    start_host, start_name = "local", "web"


def test_a_terminal_tab_of_it_says_so_and_loses_the_mark_after(qapp, monkeypatch):
    from sandbox_ai_app import terminal, theme
    monkeypatch.setattr(terminal, "TerminalView", View)
    monkeypatch.setattr(terminal.host_shell, "of", lambda view: None)
    tabs = QtWidgets.QTabWidget()
    MADE.append(tabs)
    names = ("mark_loads", "shows_start")
    made = type("Page", (), {name: getattr(terminal.TerminalsPage, name) for name in names})()
    made.tabs, made.instance_of = tabs, lambda view: None
    view, other = View(), View()
    other.start_name = "calm"
    tabs.addTab(view, "web")
    tabs.addTab(other, "calm")
    tabs.setTabToolTip(0, "Agent: sandbox-ai attach web")
    tabs.setTabToolTip(1, "Agent: sandbox-ai attach calm")
    made.mark_loads({("local", "web"): ("web works at 97 % of its memory limit", "bad")})
    assert tabs.tabToolTip(0) == "Agent: sandbox-ai attach web\nweb works at 97 % of its memory limit"
    from PySide6.QtGui import QColor
    assert tabs.tabBar().tabTextColor(0) == QColor(theme.color("bad"))
    made.mark_loads({("local", "web"): ("web works at 97 % of its memory limit", "bad")})  # (the same: once)
    assert tabs.tabToolTip(0).count("97 %") == 1 and tabs.tabToolTip(1) == "Agent: sandbox-ai attach calm"
    made.mark_loads({})
    assert tabs.tabToolTip(0) == "Agent: sandbox-ai attach web"
    assert tabs.tabBar().tabTextColor(0) != QColor(theme.color("bad"))


def test_the_monitors_history_says_how_long_a_run_worked_at_its_limits():
    from sandbox_ai_app import monitor_page
    assert monitor_page.at_limit_text({"at_limit": {"memory": 300.0, "swap": 0.0, "cpu": 7200.0}}) == \
        "memory 5 min, CPU 2.0 h"
    assert monitor_page.at_limit_text({"at_limit": {"memory": 0}}) == "" == monitor_page.at_limit_text({})
