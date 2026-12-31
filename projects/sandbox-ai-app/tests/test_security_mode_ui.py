"""The security mode of a running sandbox in the app (sandbox-ai mode): ONE "Security mode" submenu in the right-click
menu of a start (Sessions) and of a terminal tab - the five modes, the one that holds ticked, each once more "and
restart" -, the confirmation that lists what changes at once and what needs a restart, the change itself through the
backend (this machine and a host, `sandbox-ai hosts run`), and the mode in the list ("running, mode high")."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, security_mode, widgets  # noqa: E402
from conftest import read_now  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

PLAN = {"name": "work", "run": "claude-abc", "was": "medium", "mode": "high", "started": "medium",
        "direction": "stricter", "refused": None, "confirm": False, "reset": True,
        "opens": [], "closes": [{"kind": "hosts", "values": ["example.org"], "text": "HTTPS to example.org"},
                                {"kind": "run", "values": [], "text": "what was allowed during the run"}],
        "live": [{"key": "network", "text": "what it may reach by default"},
                 {"key": "approval_scope", "text": "how long an answer may hold (approval scope)"}],
        "restart": [{"key": "limits", "text": "limits: memory 4g, pids 2048", "value": "memory 4g, pids 2048"},
                    {"key": "other_workspaces_ro", "text": "workspaces: those after the first read-only",
                     "value": "others"},
                    {"key": "option", "text": "--allow-host example.org stays", "value": "--allow-host example.org"}],
        "drop": ["allow-host"], "can_live": True, "live_why": None, "can_restart": True, "restart_why": None,
        "applied": {"live": False, "restart": False}, "restart_error": None, "notes": []}


def items(page):
    from sandbox_ai_app import start_tree
    return {item.data(0, start_tree.KEY_ROLE): item for item in page.table.start_items()}


def listed(window, monkeypatch, wait, *instances):
    monkeypatch.setattr(window.sai, "instances", lambda: (list(instances), []))
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: [])
    page = window.sandboxes
    read_now(page)
    assert wait(lambda: instances[0].key in items(page))
    return page


def session(mode="medium", started=None, pending=(), **more):
    return backend.Instance("session", "session:work", "work", session="work", state="running", run="claude-abc",
                            record={"mode": mode, "mode_started": started or mode, "mode_pending": list(pending)},
                            **more)


def mode_menus(entries):
    found = []
    for entry in entries:
        if isinstance(entry, QtWidgets.QMenu):
            found.append(entry)
        elif isinstance(entry, widgets.MenuGroup):
            found += mode_menus(entry.entries)
    return found


def test_the_modes_are_the_launchers():
    home = os.environ.get("SANDBOX_AI_HOME")
    if not home:
        pytest.skip("SANDBOX_AI_HOME names no checkout")
    spec = importlib.util.spec_from_file_location("sandbox_modes_for_app_test", Path(home) / "sandbox/modes.py")
    modes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modes)
    assert backend.MODE_NAMES == modes.NAMES == security_mode.MODES
    assert set(security_mode.MODE_TIPS) == set(modes.NAMES)
    # every key `sandbox-ai mode --json` can name has its words here
    keys = {key for key, (how, _) in modes.SWITCH.items() if how}
    assert {key for key in keys if modes.SWITCH[key][0] in ("live", "both")} <= set(security_mode.LIVE_TEXTS)
    assert {key for key in keys if modes.SWITCH[key][0] in ("restart", "both")} | {"option"} <= \
        set(security_mode.RESTART_TEXTS)


def test_the_backend_calls_sandbox_ai_mode_here_and_on_a_host(window, monkeypatch):
    calls = []

    def host_run(host, *args, **kwargs):
        calls.append((host, *args))
        return 0, json.dumps({**PLAN, "applied": {"live": True, "restart": False}}), ""
    monkeypatch.setattr(window.sai, "host_run", host_run)
    assert window.sai.mode_show("claude-abc")["mode"] == "high"
    assert window.sai.mode_plan("web", "high", "ct1")["direction"] == "stricter"
    assert window.sai.mode_set("claude-abc", "high")["applied"]["live"] is True
    window.sai.mode_set("web", "paranoid", restart=True, drop=["allow-host", "mount=/a:/b:rw", "x; rm -rf /"],
                        host="ct1")
    assert calls == [("local", "mode", "claude-abc", "--json"),
                     ("ct1", "mode", "web", "high", "--dry-run", "--json"),
                     ("local", "mode", "claude-abc", "high", "--yes", "--json"),
                     ("ct1", "mode", "web", "paranoid", "--yes", "--restart", "--drop-option", "allow-host",
                      "--drop-option", "mount=/a:/b:rw", "--json")]
    for bad in (("bad name;", "high"), ("web", "strict")):
        with pytest.raises(ValueError):
            window.sai.mode_plan(*bad)
        with pytest.raises(ValueError):
            window.sai.mode_set(*bad)


def test_what_the_command_answers(window):
    refused = {**PLAN, "refused": "medium is laxer than high: confirm it with --yes"}
    assert backend.mode_answer((1, json.dumps(refused), ""))["refused"].startswith("medium is laxer")
    with pytest.raises(ValueError, match="no sandbox is running"):
        backend.mode_answer((1, json.dumps({"error": "no sandbox is running"}), "sandbox-ai mode: no sandbox"))
    with pytest.raises(ValueError) as old:
        backend.mode_answer((2, "", "sandbox-ai: unknown command 'mode'; see sandbox-ai --help"), "ct1")
    assert str(old.value) == backend.MODE_OLD
    assert "update it" in security_mode.problem_text(old.value, "ct1") and "ct1" in security_mode.problem_text(
        old.value, "ct1")
    with pytest.raises(ValueError, match="ssh: connection timed out"):
        backend.mode_answer((255, "", "ssh: connection timed out"))
    assert backend.mode_of_record({"mode": "high", "mode_started": "medium", "mode_pending": ["limits: 4g", 5]}) == \
        ("high", "medium", ["limits: 4g"])
    assert backend.mode_of_record({"mode": "strict"}) == (None, None, []) and backend.mode_of_record(None)[0] is None


def test_the_right_click_menu_has_one_security_mode_entry(window, monkeypatch, wait):
    page = listed(window, monkeypatch, wait, session("high", "medium", ["limits: memory 4g, pids 2048"]))
    found = items(page)
    page.table.setCurrentItem(found["session:work"])
    menus = [menu for menu in mode_menus(page.table_menu_entries()) if menu.title() == "Security mode"]
    assert len(menus) == 1
    actions = menus[0].actions()
    assert [a.text() for a in actions if not a.isSeparator()] == [
        "Everything allowed", "lax", "low", "medium", "high", "paranoid", "Everything allowed and restart",
            "lax and restart", "low and restart", "medium and restart",
        "high and restart", "paranoid and restart"]
    assert sum(1 for a in actions if a.isSeparator()) == 1
    assert [a.text() for a in actions if a.isChecked()] == ["high"]
    high = next(a for a in actions if a.text() == "high")
    assert "(holds now)" in high.toolTip() and "It started as medium." in high.toolTip()
    assert "A restart still sets: limits: memory 4g, pids 2048" in high.toolTip() and high.isEnabled()
    assert all(a.isEnabled() for a in actions if not a.isSeparator())
    # the whole menu, as it is shown: the submenu is there once, with its entries
    shown = widgets.context_menu(page, page.table_menu_entries())
    titles = [a.text() for a in shown.actions() if a.menu() is not None]
    assert titles.count("Security mode") == 1
    # the list says it too
    assert found["session:work"].text(6) == "running, mode high"
    assert "Security mode: high (was medium at the start)" in found["session:work"].toolTip(0)
    assert "Security mode: high (was medium at the start)" in page.detail.text()


def test_a_start_that_does_not_run_or_several_have_the_entry_disabled_with_the_reason(window, monkeypatch, wait):
    stopped = backend.Instance("session", "session:work", "work", session="work", state="stopped", record={})
    page = listed(window, monkeypatch, wait, session())
    menu = page.mode_menu(instance=stopped)
    assert all(not a.isEnabled() and "It does not run." in a.toolTip() for a in menu.actions() if not a.isSeparator())
    assert not any(a.isChecked() for a in menu.actions())
    mcp = backend.Instance("mcp", "mcp:fetch", "fetch", mcp="fetch", state="running", run="mcp-fetch")
    assert "MCP server" in security_mode.why_not(mcp) and security_mode.why_not(None)
    paused = session()
    paused.state = "paused"
    assert "resume it first" in security_mode.why_not(paused)
    assert security_mode.why_not(session()) is None
    # the mode that holds is not offered again (nothing would change), unless a restart is still owed
    same = security_mode.menu_for(page, session("medium"), lambda mode, restart: None)
    assert [a.text() for a in same.actions() if not a.isSeparator() and not a.isEnabled()] == ["medium"]


def test_choosing_a_mode_shows_both_parts_first_and_then_changes_it(window, monkeypatch, wait):
    page = listed(window, monkeypatch, wait, session())
    page.table.setCurrentItem(items(page)["session:work"])
    calls, notices = [], []
    monkeypatch.setattr(window, "notify", lambda title, text, level="warning", action=None: notices.append(
        (title, text, level)))
    monkeypatch.setattr(window.sai, "mode_plan", lambda run, mode, host="local": calls.append(
        ("plan", host, run, mode)) or dict(PLAN))
    monkeypatch.setattr(window.sai, "mode_set", lambda run, mode, restart=False, drop=(), host="local": calls.append(
        ("set", host, run, mode, restart, list(drop))) or {**PLAN, "applied": {"live": True, "restart": False}})
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "now", raising=False)
    widgets.SHOWN.clear()
    menu = page.mode_menu()
    next(a for a in menu.actions() if a.text() == "high").trigger()
    assert wait(lambda: len(calls) == 2 and not widgets.busy(page))
    assert calls == [("plan", "local", "claude-abc", "high"), ("set", "local", "claude-abc", "high", False, [])]
    title, text, _ = widgets.SHOWN[0]
    assert title == "work: security mode medium → high"
    assert text.splitlines()[0] == "high is stricter than medium."
    assert "At once, while it runs:" in text and "  • what it may reach by default" in text
    assert "  • Closes: HTTPS to example.org" in text and "the mode asks again" in text
    assert "Only with a restart (until then as it started):" in text
    assert "  • limits: memory 4g, pids 2048 (at once by hand: Limits…)" in text
    assert "  • read-only workspaces (those after the first)" in text
    assert "--allow-host example.org stays until the restart" in text
    assert "A restart ends its running processes" in text
    assert notices and notices[-1][0] == "work: security mode medium → high" and notices[-1][2] == "success"
    assert "work is in the mode high now." in notices[-1][1] and "A restart still sets: limits" in notices[-1][1]


def test_and_restart_keeps_the_mode_in_the_start_and_leaves_out_what_it_refuses(window, monkeypatch, wait):
    page = listed(window, monkeypatch, wait, session())
    page.table.setCurrentItem(items(page)["session:work"])
    calls, notices = [], []
    monkeypatch.setattr(window, "notify", lambda title, text, level="warning", action=None: notices.append(text))
    monkeypatch.setattr(window.sai, "mode_plan", lambda run, mode, host="local": dict(PLAN))
    monkeypatch.setattr(window.sai, "mode_set", lambda run, mode, restart=False, drop=(), host="local": calls.append(
        (run, mode, restart, list(drop))) or {**PLAN, "applied": {"live": True, "restart": True}})
    monkeypatch.setattr(widgets, "AUTO_CHOICE", None, raising=False)  # the first choice: the one asked for
    assert [key for key, _ in security_mode.choices(PLAN, restart=True)] == ["restart", "now"]
    assert [key for key, _ in security_mode.choices(PLAN)] == ["now", "restart"]
    next(a for a in page.mode_menu().actions() if a.text() == "high and restart").trigger()
    assert wait(lambda: calls and not widgets.busy(page))
    assert calls == [("claude-abc", "high", True, ["allow-host"])]
    assert "work was started again in the mode high." in notices[-1]


def test_a_refusal_an_old_host_and_a_cancel_change_nothing(window, monkeypatch, wait):
    page = listed(window, monkeypatch, wait, session("high"))
    page.table.setCurrentItem(items(page)["session:work"])
    sets = []
    monkeypatch.setattr(window.sai, "mode_set", lambda *a, **k: sets.append(a) or {})
    floor = "the security mode medium is below the floor of this start, high (the preset's mode high)"
    monkeypatch.setattr(window.sai, "mode_plan", lambda run, mode, host="local": {
        **PLAN, "was": "high", "mode": "medium", "direction": "laxer", "refused": floor})
    widgets.SHOWN.clear()
    next(a for a in page.mode_menu().actions() if a.text() == "medium").trigger()
    assert wait(lambda: widgets.SHOWN and not widgets.busy(page))
    assert widgets.SHOWN[-1][0] == "work: security mode high → medium" and floor in widgets.SHOWN[-1][1]
    assert widgets.SHOWN[-1][1].startswith("Not changed: ") and sets == []

    def old(run, mode, host="local"):
        raise ValueError(backend.MODE_OLD)
    monkeypatch.setattr(window.sai, "mode_plan", old)
    widgets.SHOWN.clear()
    next(a for a in page.mode_menu().actions() if a.text() == "paranoid").trigger()
    assert wait(lambda: widgets.SHOWN and not widgets.busy(page))
    assert "cannot change a running sandbox's security mode yet" in widgets.SHOWN[-1][1] and sets == []
    # a laxer mode says what opens, and Cancel leaves everything as it is
    laxer = {**PLAN, "was": "high", "mode": "lax", "direction": "laxer", "confirm": True, "closes": [], "restart": [],
             "opens": [{"kind": "everything", "values": [], "text": "every outbound destination, real DNS lookups"}]}
    monkeypatch.setattr(window.sai, "mode_plan", lambda run, mode, host="local": laxer)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    next(a for a in page.mode_menu().actions() if a.text() == "lax").trigger()
    assert wait(lambda: widgets.SHOWN and not widgets.busy(page))
    text = widgets.SHOWN[-1][1]
    assert "lax is laxer than high." in text and "  • Opens: every outbound destination" in text
    assert "A laxer mode is your decision" in text and sets == []


def test_a_plan_that_cannot_change_while_it_runs_offers_the_restart_only():
    plan = {**PLAN, "can_live": False, "live_why": "it was started by an older sandbox-ai", "live": []}
    assert [key for key, _ in security_mode.choices(plan)] == ["restart"]
    text = security_mode.plan_text(plan)
    assert "Not while it runs: it was started by an older sandbox-ai" in text and "At once" not in text
    neither = {**plan, "can_restart": False, "restart_why": "it is a task without a kept start"}
    assert security_mode.choices(neither) == []
    assert "It cannot be restarted with another mode: it is a task without a kept start" in \
        security_mode.plan_text(neither)


def test_a_terminal_tabs_menu_has_the_same_submenu(window, monkeypatch, wait):
    from sandbox_ai_app import terminal
    instance = session("high", "medium")
    listed(window, monkeypatch, wait, instance)
    menu = window.mode_menu_for(window, instance)
    assert menu is not None and menu.title() == "Security mode"
    assert [a.text() for a in menu.actions() if a.isChecked()] == ["high"]
    unknown = backend.Instance("session", "session:other", "other", session="other", state="running", run="x-1")
    assert window.mode_menu_for(window, unknown) is None
    # the Terminals page asks the window for it, between "While it runs" and Close tab
    source = Path(terminal.__file__).read_text()
    assert source.index("self.run_menu(instance),") < source.index("self.mode_menu(instance),") < \
        source.index('(tr("Close tab")')
    page = type("Page", (), {"mode_menu_request": staticmethod(lambda parent, chosen: ("menu", chosen)),
                             "mode_menu": terminal.TerminalsPage.mode_menu})()
    assert page.mode_menu(instance) == ("menu", instance) and page.mode_menu(None) is None
    assert "page.mode_menu_request = self.mode_menu_for" in Path(terminal.__file__).with_name("ui_window_chrome.py").read_text()


def test_german(window, monkeypatch, wait):
    i18n.set_language("de")
    try:
        menu = security_mode.menu_for(window, session("high", "medium"), lambda mode, restart: None)
        assert menu.title() == "Sicherheitsmodus"
        assert [a.text() for a in menu.actions() if not a.isSeparator()][6:] == [
            f"{'Alles erlaubt' if mode == 'open' else mode} und neu starten" for mode in backend.MODE_NAMES]
        assert [a.text() for a in menu.actions()][0] == "Alles erlaubt"
        text = security_mode.plan_text(PLAN)
        assert "high ist strenger als medium." in text and "Sofort, im laufenden Betrieb:" in text
        assert "Schließt: HTTPS zu example.org" in text and "Nur mit einem Neustart" in text
        assert security_mode.mode_text({"mode": "high", "mode_started": "medium"}, long=True) == \
            "high (beim Start: medium)"
    finally:
        i18n.set_language("en")



def test_a_laxer_mode_and_a_restart_are_asked_through_the_apps_confirmation_policy(window, monkeypatch, wait):
    """ask_first with mode-laxer / mode-restart (backend.NEEDS_CONFIRM, Cancel the default); a stricter mode is shown
    and changed with one click - and a No to the question changes nothing."""
    page = listed(window, monkeypatch, wait, session("high"))
    page.table.setCurrentItem(items(page)["session:work"])
    asked, sets = [], []
    real = widgets.ask_first
    monkeypatch.setattr(widgets, "ask_first", lambda parent, action, *rest, **kw: asked.append(action) or
                        real(parent, action, *rest, **kw))
    monkeypatch.setattr(window, "notify", lambda *a, **k: None)
    monkeypatch.setattr(window.sai, "mode_set", lambda run, mode, restart=False, drop=(), host="local": sets.append(
        (mode, restart)) or {**PLAN, "applied": {"live": True, "restart": restart}})
    laxer = {**PLAN, "was": "high", "mode": "lax", "direction": "laxer", "confirm": True, "closes": [], "restart": [],
             "opens": [{"kind": "everything", "values": [], "text": "every outbound destination, real DNS lookups"}]}
    monkeypatch.setattr(window.sai, "mode_plan", lambda run, mode, host="local": dict(laxer if mode == "lax" else PLAN))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    next(a for a in page.mode_menu().actions() if a.text() == "lax").trigger()
    assert wait(lambda: asked and not widgets.busy(page))
    assert asked == ["mode-laxer"] and sets == []  # Cancel: nothing changed
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    next(a for a in page.mode_menu().actions() if a.text() == "lax").trigger()
    assert wait(lambda: sets and not widgets.busy(page))
    assert asked == ["mode-laxer", "mode-laxer"] and sets == [("lax", False)]
    next(a for a in page.mode_menu().actions() if a.text() == "high and restart").trigger()
    assert wait(lambda: len(sets) == 2 and not widgets.busy(page))
    assert asked[-1] == "mode-restart" and sets[-1] == ("high", True)
    next(a for a in page.mode_menu().actions() if a.text() == "paranoid").trigger()  # (PLAN: stricter, no confirm)
    assert wait(lambda: len(sets) == 3 and not widgets.busy(page))
    assert len(asked) == 3, "a stricter mode is not asked through the policy for what weakens"


def test_open_is_everything_allowed_and_asked_as_lax_is(window, monkeypatch, wait):
    """The mode open (0.2.90): shown as "Everything allowed" with one line (its tooltip), confirmed by the same one
    question a laxer mode gets (mode-laxer) - no further question."""
    page = listed(window, monkeypatch, wait, session("medium"))
    page.table.setCurrentItem(items(page)["session:work"])
    entry = next(a for a in page.mode_menu().actions() if a.text() == "Everything allowed")
    assert "telemetry stays off" in entry.toolTip() and entry.objectName() == "mode-open"
    asked, sets = [], []
    monkeypatch.setattr(widgets, "ask_first", lambda parent, action, *rest, **kw: asked.append(action) or True)
    monkeypatch.setattr(widgets, "confirm", lambda *a, **k: asked.append("confirm") or True)
    monkeypatch.setattr(window, "notify", lambda *a, **k: None)
    monkeypatch.setattr(window.sai, "mode_set", lambda run, mode, restart=False, drop=(), host="local": sets.append(
        (mode, restart)) or {**PLAN, "applied": {"live": True, "restart": restart}})
    opened = {**PLAN, "was": "medium", "mode": "open", "direction": "laxer", "confirm": True, "closes": [],
              "live": [{"key": "network"}, {"key": "pentest_all"}, {"key": "decide"}],
              "restart": [{"key": "addresses", "value": "open"}, {"key": "privacy_check", "value": "off"}],
              "opens": [{"kind": "everything", "values": [], "text": "every outbound destination, real DNS lookups"}]}
    monkeypatch.setattr(window.sai, "mode_plan", lambda run, mode, host="local": dict(opened))
    text = security_mode.plan_text(opened)
    assert "no request filtering (--pentest-all)" in text and "this machine's loopback" in text
    entry.trigger()
    assert wait(lambda: sets and not widgets.busy(page))
    assert asked == ["mode-laxer"] and sets == [("open", False)]

