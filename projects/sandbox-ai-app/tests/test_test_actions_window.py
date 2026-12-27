"""Security test allowances… (user 2026-12-10: a security test must never be stopped by the URL guard with no way to unblock it,
and not need a restart for it): the window in Terminals › While it runs and on the Sessions page (Network), the button in the
Network allowances window, "Allow this…" in the Blocked list, what it sends (sandbox-ai approvals kinds RUN ... on the run's
host), the Pentest preset, the switch for all test actions, the callback services as a switch of their own, the administrator's
policy greyed with why, the security test patterns (a row each with its values and its sub-rule tick: SQL injection allowed
but not destructive SQL), and what the Board's decide field keeps of these decisions."""
import json
import os
import sys
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import allowances_window as AW, approvals_sections as AS, backend, decide_field as DF, widgets  # noqa: E402
from sandbox_ai_app import test_actions_window as TW  # noqa: E402

RUN = "web-1"
SHOWN = {"run": RUN, "https": [{"address": "192.0.2.10", "names": ["app.example.org", "api.example.org"]}],
         "tcp": [{"address": "192.0.2.4", "port": 8080, "names": ["lab.example.org"]}], "dns": [], "host_ports": [],
         "started": [], "git": [], "api_keys": []}


class FakeSai:
    """host_run as the window asks it: `approvals kinds RUN --json` (the decisions, what the policy holds back) and `net show`."""

    def __init__(self, decide=None, forbidden=(), max_scope="always"):
        self.decide, self.forbidden, self.max_scope = dict(decide or {}), list(forbidden), max_scope
        self.asked, self.failure = [], None

    def host_run(self, host, *args, timeout=120, **more):
        args = list(args)
        self.asked.append((host, args))
        if args[:2] == ["net", "show"]:
            return 0, json.dumps(SHOWN), ""
        if args[:2] == ["approvals", "kinds"]:
            words = [a for a in args[3:] if "=" in a]
            if words and self.failure:
                return 1, "", self.failure
            for word in words:
                key, _, value = word.partition("=")
                if value in ("default", "none", "deny") and key.partition("@")[0] != "pushes":
                    self.decide.pop(key, None)
                else:
                    self.decide[key] = value
            return 0, json.dumps({"decide": self.decide, "answered": 0, "forbidden": self.forbidden,
                                  "max_scope": self.max_scope}), ""
        return 0, "", ""

    def call(self, *args, **more):
        return self.host_run("local", *args, **more)

    def sent(self):
        """The `approvals kinds` commands that set something: [(host, argv)]."""
        return [(host, args) for host, args in self.asked if args[:2] == ["approvals", "kinds"]
                and any("=" in a for a in args[3:])]


@pytest.fixture
def opened(qapp, wait, monkeypatch):
    windows = []

    def make(sai=None, host="local", **kwargs):
        sai = sai or FakeSai()
        window = TW.TestActionsWindow(None, sai, host, RUN, **kwargs)
        windows.append(window)
        assert wait(lambda: window.reading is None and window.current is not None and sai.asked, 20)
        assert wait(lambda: window.host_list.count() == 3 or window.ended, 20)
        return window, sai
    yield make
    for window in windows:
        window.timer.stop()
        window.deleteLater()


def test_it_lists_the_actions_and_the_security_test_patterns_with_their_rules(opened):
    window, sai = opened()
    assert window.windowTitle() == "Security test allowances of web-1"
    assert [(row[1]) for row in TW.ROWS] == [
        "URLs in requests (SSRF)", "Proxy requests", "Relay services", "Exfiltration and tunnel services",
        "Cross-site scripting payloads", "SQL injection payloads", "Path traversal", "Command injection payloads",
        "Destructive HTTP requests (DELETE, PUT, PATCH)", "Destructive SQL (DROP, DELETE, TRUNCATE, UPDATE ...)"]
    assert not hasattr(window, "undetected")  # (none is "detection comes later" any more: the six are rows)
    sqli = window.boxes["sqli"]
    assert [sqli.itemData(i) for i in range(sqli.count())] == ["default", "allow", "report", "ask", "block"]
    assert set(window.ticks) == {"sqli", "command-injection", "destructive-sql", "destructive-http"}
    assert window.ticks["sqli"].text() == "but block destructive SQL (DROP, DELETE, UPDATE, INSERT ...)"
    assert not window.ticks["sqli"].isEnabled()  # (a rule goes with Allow, Report or Ask: not with the default)
    assert [window.host_list.item(i).text() for i in range(3)] == ["api.example.org", "app.example.org", "lab.example.org"]
    assert window.opens.text().startswith("Nothing is loosened") and not window.apply_button.isEnabled()


def test_the_model_here_is_the_one_of_sandbox_ai(qapp):
    here = os.environ.get("SANDBOX_AI_HOME")
    if not here:
        pytest.skip("set SANDBOX_AI_HOME")
    sys.path.insert(0, str(Path(here) / "sandbox"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_test_actions_app", Path(here) / "sandbox/test_actions.py")
    model = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(model)
    runtime = model.runtime()
    detected = [action for action in model.ACTIONS if action["detected"]]
    # the rows are the actions that loosen a kind each; oob-callback is the switch of its own
    assert {row[0] for row in TW.ROWS} | {TW.OOB[0]} == {action["id"] for action in detected}
    in_all = tuple(row[0] for row in TW.ROWS if row[2] not in ("exfil", "destructive-http", "destructive-sql"))
    assert set(in_all) | {"oob-callback"} == set(runtime.TEST_ACTION_ALL)
    assert runtime.TEST_ACTION_FUTURE == () and TW.PENTEST_VALUES == runtime.PENTEST_VALUES == model.PENTEST_PRESET.__class__(
        {kind: model.PENTEST_PRESET[kind] for kind in TW.PENTEST_VALUES})
    assert DF.ATTACK_CATEGORIES == runtime.ATTACK_CATEGORIES and DF.ATTACK_BASES == runtime.ATTACK_BASES
    assert DF.ATTACK_LABELS == runtime.ATTACK_LABELS
    assert DF.ATTACK_EXCEPTIONS == {kind: tuple(names) for kind, names in runtime.ATTACK_EXCEPTIONS.items()}
    for kind, (word, ids, _, bases) in TW.TICKS.items():
        assert kind in runtime.ATTACK_CATEGORIES and set(bases) <= set(runtime.ATTACK_BASES)
        assert all(item in (runtime.ATTACK_EXCEPTIONS[kind] if word == "except" else runtime.ATTACK_LABELS[kind])
                   for item in ids.split(","))
        runtime.attack_value(kind, f"{bases[0]}+{word}={ids}")  # (a value the proxy takes)
    for ident, _, kind, values, loosen, _ in TW.ROWS:
        action = model.BY_ID[ident]
        assert kind == action["decide"] and loosen == action["allow"]
        assert [v for v, _ in values if v != "default"] and {v for v, _ in values} - {"default"} <= \
            set(runtime.GUARD_VALUES[kind])
    assert DF.GUARD_VALUES == runtime.GUARD_VALUES and DF.GUARD_LAX == runtime.GUARD_LAX
    assert set(DF.TEST_ACTIONS) == {*runtime.TEST_ACTION_KIND, *runtime.TEST_ACTION_FUTURE}


def choose(window, kind, value):
    box = window.boxes[kind]
    box.setCurrentIndex(box.findData(value))


def test_apply_asks_the_run_on_its_host_after_a_confirmation_and_for_the_hosts_chosen(opened, wait):
    window, sai = opened(host="lab")
    choose(window, "embedded-urls", "allow")
    choose(window, "proxy-requests", "allow-inner")
    assert "URLs to hosts this run may not reach" in window.opens.text() and "forward it" in window.opens.text()
    assert not window.apply_button.isEnabled() and "understand" in window.apply_button.toolTip()
    window.understood.setChecked(True)
    assert window.apply_button.isEnabled()
    window.scope_hosts.setChecked(True)
    window.host_list.item(1).setCheckState(Qt.CheckState.Checked)  # app.example.org
    window.extra.setText("Scope.Example.Org")
    window.apply_button.click()
    assert wait(lambda: sai.sent(), 20)
    host, args = sai.sent()[0]
    assert host == "lab" and args[:3] == ["approvals", "kinds", RUN] and args[-1] == "--json" and "--keep" not in args
    words = [a for a in args if "=" in a]
    assert "embedded-urls@app.example.org=allow" in words and "proxy-requests@app.example.org=allow-inner" in words
    assert "embedded-urls@scope.example.org=allow" in words and "proxy-requests@scope.example.org=allow-inner" in words
    assert "test-actions@app.example.org=none" in words and "relays@app.example.org=default" in words
    assert wait(lambda: "Done" in window.message.text(), 20)
    assert sai.decide["embedded-urls@app.example.org"] == "allow"


def test_the_whole_run_and_keep_for_later_starts(opened, wait):
    window, sai = opened()
    choose(window, "relays", "allow")
    window.understood.setChecked(True)
    window.keep_button.click()
    assert wait(lambda: sai.sent(), 20)
    args = sai.sent()[0][1]
    assert "--keep" in args and [a for a in args if "=" in a] == ["relays=allow"]  # (a default is no setting to keep)
    assert wait(lambda: "kept in the project file" in window.message.text(), 20)


def test_the_switch_for_all_the_callback_switch_and_the_precedence(opened):
    window, sai = opened()
    window.all_switch.setChecked(True)
    assert "test-actions=all" in window.words()
    assert "every test action" in window.opens.text()
    window.all_switch.setChecked(False)
    window.oob.setChecked(True)
    assert "exfil=allow-oob" in window.words() and "Callback" in window.oob.text()
    choose(window, "exfil", "allow")  # exfiltration as a whole covers its callback group
    assert "exfil=allow" in window.words() and not window.oob.isEnabled()
    choose(window, "exfil", "default")
    window.oob.setChecked(False)
    assert "exfil=default" in window.words() and "test-actions=none" in window.words()


def test_the_pentest_preset_allows_urls_and_inner_proxy_requests_for_the_runs_hosts_and_leaves_the_callbacks_off(opened):
    window, sai = opened()
    window.oob.setChecked(True)
    window.preset.click()
    assert window.scope_hosts.isChecked() and len(window.hosts()) == 3 and not window.oob.isChecked()
    words = window.words()
    for host in ("api.example.org", "app.example.org", "lab.example.org"):
        assert f"embedded-urls@{host}=allow" in words and f"proxy-requests@{host}=allow-inner" in words
        assert f"exfil@{host}=default" in words and f"relays@{host}=default" in words
    # the security test patterns' defaults: SQL injection allowed but not destructive SQL, ...
    for host in ("api.example.org", "app.example.org", "lab.example.org"):
        assert f"sqli@{host}=allow+except=destructive-sql" in words and f"destructive-sql@{host}=block" in words
        assert f"command-injection@{host}=allow+except=destructive-commands" in words
        assert f"xss@{host}=allow" in words and f"path-traversal@{host}=allow" in words
        assert f"destructive-http@{host}=ask" in words
    assert window.ticks["sqli"].isChecked() and window.ticks["command-injection"].isChecked()
    assert not window.ticks["destructive-sql"].isChecked()
    assert TW.decision_words(["h.example.org"]) == [
        "embedded-urls@h.example.org=allow", "proxy-requests@h.example.org=allow-inner",
        "sqli@h.example.org=allow+except=destructive-sql", "xss@h.example.org=allow", "path-traversal@h.example.org=allow",
        "command-injection@h.example.org=allow+except=destructive-commands", "destructive-http@h.example.org=ask",
        "destructive-sql@h.example.org=block"]
    assert TW.decision_words()[:2] == ["embedded-urls=allow", "proxy-requests=allow-inner"] and len(TW.decision_words()) == 8
    assert not window.apply_button.isEnabled()  # (it still needs the confirmation)
    window.understood.setChecked(True)
    assert window.apply_button.isEnabled()


def test_the_security_test_patterns_send_their_value_with_the_rule_and_lift_a_block(opened, wait):
    window, sai = opened(FakeSai(decide={"sqli": "allow+except=destructive-sql", "destructive-sql": "block+allow=update-with-where",
                                         "xss": "report"}))
    assert window.boxes["sqli"].currentData() == "allow" and window.ticks["sqli"].isChecked()  # (what the run holds)
    assert window.boxes["destructive-sql"].currentData() == "block" and window.ticks["destructive-sql"].isChecked()
    assert window.boxes["xss"].currentData() == "report" and window.boxes["path-traversal"].currentData() == "default"
    assert window.words()[-6:] == ["xss=report", "sqli=allow+except=destructive-sql", "path-traversal=default",
                                   "command-injection=default", "destructive-http=default",
                                   "destructive-sql=block+allow=update-with-where"]
    assert "• sqli=allow+except=destructive-sql:" in window.opens.text() and "• xss=report:" in window.opens.text()
    window.ticks["sqli"].setChecked(False)  # lifting: the plain allow has no rule held back
    assert "sqli=allow" in window.words() and not window.apply_button.isEnabled()  # (needs the confirmation)
    assert "• sqli=allow:" in window.opens.text()
    window.understood.setChecked(True)
    window.apply_button.click()
    assert wait(lambda: sai.sent(), 20)
    assert "sqli=allow" in sai.sent()[0][1] and sai.decide["sqli"] == "allow"
    # a rule goes with some choices only: Block has none to hold back, the default none at all
    window.boxes["sqli"].setCurrentIndex(window.boxes["sqli"].findData("block"))
    assert not window.ticks["sqli"].isEnabled() and window.row_value("sqli") == "block"
    window.boxes["sqli"].setCurrentIndex(window.boxes["sqli"].findData("report"))
    window.ticks["sqli"].setChecked(True)
    assert window.ticks["sqli"].isEnabled() and window.row_value("sqli") == "report+except=destructive-sql"


def test_a_block_is_not_a_loosening_and_a_label_that_passes_is(opened):
    window, sai = opened()
    choose(window, "destructive-sql", "block")
    window.understood.setChecked(False)
    assert window.opens.text().startswith("Nothing is loosened") and window.words()[-1] == "destructive-sql=block"
    window.ticks["destructive-sql"].setChecked(True)
    assert window.words()[-1] == "destructive-sql=block+allow=update-with-where"
    assert "destructive-sql=block+allow=update-with-where" in window.opens.text()  # (it lets UPDATE ... WHERE pass)
    window.ticks["destructive-sql"].setChecked(False)
    choose(window, "destructive-http", "ask")
    window.ticks["destructive-http"].setChecked(True)
    assert window.words()[-2] == "destructive-http=ask+allow=put,patch"
    choose(window, "sqli", "allow")
    assert window.opens.text().count("•") == 2  # (the label that passes and SQL injection allowed)
    assert "• destructive-http=ask+allow=put,patch:" in window.opens.text() and "• sqli=allow:" in window.opens.text()


def test_the_policy_greys_what_it_forbids_with_why(opened):
    window, sai = opened(FakeSai(forbidden=["exfil", "relays"]))
    assert not window.all_switch.isEnabled() and "forbids loosening" in window.all_switch.toolTip()
    assert not window.oob.isEnabled() and "forbid_decide" in window.oob.toolTip()
    relays = window.boxes["relays"]
    lax = {relays.itemData(i): relays.model().item(i).isEnabled() for i in range(relays.count())}
    assert lax == {"default": True, "deny": True, "ask": False, "allow": False}
    assert window.notice.isVisibleTo(window) and "Relay services" in window.notice.text()
    choose(window, "embedded-urls", "allow")  # a kind it does not name stays free
    window.understood.setChecked(True)
    assert window.apply_button.isEnabled()
    window.boxes["relays"].setCurrentIndex(window.boxes["relays"].findData("allow"))  # (forced, as a stale choice would be)
    assert not window.apply_button.isEnabled() and "forbids loosening" in window.apply_button.toolTip()


def test_the_policy_that_forbids_an_attack_pattern_greys_what_loosens_it(opened):
    window, sai = opened(FakeSai(forbidden=["sqli", "destructive-http"]))
    sqli = window.boxes["sqli"]
    assert {sqli.itemData(i): sqli.model().item(i).isEnabled() for i in range(sqli.count())} == {
        "default": True, "allow": False, "report": False, "ask": False, "block": True}
    assert not window.all_switch.isEnabled()  # (all would switch sqli on as a report)
    assert "Cross-site" not in window.notice.text() and "SQL injection payloads" in window.notice.text()
    choose(window, "destructive-http", "block")
    window.ticks["destructive-http"].setChecked(True)  # (a label that passes loosens: held back)
    assert not window.ticks["destructive-http"].isEnabled() and "forbids" in window.ticks["destructive-http"].toolTip()
    choose(window, "sqli", "block")  # (a stricter value is still yours)
    window.understood.setChecked(True)
    assert window.apply_button.isEnabled() is False or window.opens.text().startswith("Nothing")


def test_a_policy_that_approves_once_or_for_the_run_only(opened):
    window, sai = opened(FakeSai(max_scope="once"))
    choose(window, "relays", "allow")
    window.understood.setChecked(True)
    assert not window.apply_button.isEnabled() and "approves at most once" in window.apply_button.toolTip()
    window2, sai2 = opened(FakeSai(max_scope="run"))
    choose(window2, "relays", "allow")
    window2.understood.setChecked(True)
    assert window2.apply_button.isEnabled() and not window2.keep_button.isEnabled()
    assert "approves at most for the run" in window2.keep_button.toolTip()


def test_a_refusals_allow_this_opens_it_preselected(opened):
    window, sai = opened(preselect={"category": "relays", "host": "r.example.org", "value": "allow"})
    assert window.boxes["relays"].currentData() == "allow" and window.scope_hosts.isChecked()
    assert window.hosts() == ["r.example.org"]
    window.understood.setChecked(True)
    assert "relays@r.example.org=allow" in window.words()
    oob, _ = opened(preselect={"category": "exfil", "host": "x.oast.example", "value": "allow-oob"})
    assert oob.oob.isChecked() and "exfil@x.oast.example=allow-oob" in oob.words()
    # a refusal of the security test patterns: that category and host, the plain allow (the rule of the row goes)
    held, _ = opened(FakeSai(decide={"sqli": "allow+except=destructive-sql"}),
                     preselect={"category": "sqli", "host": "app.example.org", "value": "allow"})
    assert held.boxes["sqli"].currentData() == "allow" and not held.ticks["sqli"].isChecked()
    assert held.hosts() == ["app.example.org"] and "sqli@app.example.org=allow" in held.words()


def test_a_failure_is_said_and_the_end_of_the_run_ends_the_window(opened, wait):
    window, sai = opened()
    sai.failure = "the administrator's policy forbids loosening relays (forbid_decide): relays=allow is not set"
    choose(window, "relays", "allow")
    window.understood.setChecked(True)
    window.apply_button.click()
    assert wait(lambda: "Not done" in window.message.text() and "forbids loosening" in window.message.text(), 20)
    window.end()
    assert window.notice.isVisibleTo(window) and "has ended" in window.notice.text()
    assert not window.apply_button.isEnabled() and not window.keep_button.isEnabled() and not window.preset.isEnabled()


def test_the_decide_field_keeps_the_url_guards_decisions_and_the_board_warns_in_a_strict_mode(qapp):
    field = DF.DecideField()
    try:
        words = ["embedded-urls@t.example.org=allow", "proxy-requests=allow-inner", "test-actions@t.example.org=ssrf,xss",
                 "exfil=allow-oob", "pushes=deny", "relays=maybe"]
        field.set_value(words)
        assert field.value() == ["pushes=deny", "embedded-urls@t.example.org=allow", "proxy-requests=allow-inner",
                                 "test-actions@t.example.org=ssrf,xss", "exfil=allow-oob"]
        assert "relays=maybe" in field.note.text()
        field.boxes["pushes"].setCurrentIndex(0)
        assert field.value()[0] == "embedded-urls@t.example.org=allow"  # (a drop-down changes nothing of the others)
    finally:
        field.deleteLater()
    field = DF.DecideField()
    try:
        field.set_value(["sqli@t.example.org=allow+except=destructive-sql", "destructive-sql=block", "xss=bogus",
                         "sqli=allow+except=nothing", "destructive-sql=allow+allow=drop"])
        assert field.value() == ["sqli@t.example.org=allow+except=destructive-sql", "destructive-sql=block"]
        assert "xss=bogus" in field.note.text() and "sqli=allow+except=nothing" in field.note.text()
    finally:
        field.deleteLater()
    assert DF.loosens("sqli", "allow+except=destructive-sql") and DF.loosens("destructive-sql", "block+allow=insert")
    assert not DF.loosens("destructive-sql", "block") and DF.loosens("destructive-http@h.example.org", "ask")
    assert DF.loosens("exfil", "allow-oob") and DF.loosens("embedded-urls@h.example.org", "report")
    assert not DF.loosens("embedded-urls", "block") and not DF.loosens("test-actions", "none") and \
        not DF.loosens("relays", "deny") and DF.loosens("pushes", "allow")


# -- where it opens --

from test_projects import env, project, window  # noqa: E402,F401 - shared fixtures


def running(page_window, name="web", run=RUN):
    instance = backend.Instance("session", f"local:{name}", name, run=run, state="running", agent="claude",
                                session=name)
    page_window.sandboxes.instances[instance.key] = instance
    page_window.sandboxes.show_instances()
    return instance


def test_the_run_menus_of_a_terminal_tab_and_the_sessions_page_have_it(window, monkeypatch, wait):  # noqa: F811
    sai = FakeSai()
    monkeypatch.setattr(window.sandboxes.sai, "host_run", sai.host_run)
    monkeypatch.setattr(window.sandboxes.sai, "call", sai.call)
    instance = running(window)
    page = window.sandboxes
    page.table.selectRow(0)
    page.update_buttons()
    button = page.run_named["test-actions"]
    assert button.isEnabled() and button.label == "Security test allowances…"
    network = next(entry for entry in page.table_menu_entries()
                   if isinstance(entry, widgets.MenuGroup) and entry.title == "Network")
    assert "Security test allowances…" in [widgets.button_text(b) for b in network.entries]
    menu = window.run_menu_for(window, instance)  # Terminals › While it runs
    entry = next(a for a in menu.actions() if a.text() == "Security test allowances…")
    assert entry.isEnabled()
    entry.trigger()
    assert wait(lambda: ("local", RUN) in TW.WINDOWS, 20)
    opened_window = TW.WINDOWS[("local", RUN)]
    assert wait(lambda: opened_window.reading is None and sai.asked, 20)
    assert ["approvals", "kinds", RUN, "--json"] in [args for _, args in sai.asked]
    button.click()  # the same window raised, not a second one
    assert TW.WINDOWS == {("local", RUN): opened_window}
    opened_window.timer.stop()
    opened_window.close()


def test_it_is_greyed_with_a_reason_for_a_paused_start_and_the_allowances_window_has_a_button_to_it(window, monkeypatch, wait):  # noqa: F811
    instance = running(window)
    instance.state = "paused"
    page = window.sandboxes
    page.show_instances()
    page.table.selectRow(0)
    page.update_buttons()
    assert widgets.fix_of(page.run_named["test-actions"]) and "paused" in page.run_named["test-actions"].toolTip()
    from test_allowances_window import FakeSai as AllowancesSai
    sai = AllowancesSai()
    shown = AW.AllowancesWindow(None, sai, "local", RUN)
    try:
        assert shown.test_actions_button.text() == "Security test allowances…"
    finally:
        shown.timer.stop()
        shown.deleteLater()


def test_allow_this_in_the_blocked_list_opens_the_window_preselected(window, monkeypatch, wait):  # noqa: F811
    sai = FakeSai()
    section = AS.BlockedSection(sai, type("Header", (), {"runs": {}, "records": lambda self: [], "run": lambda self: None,
                                                        "remote_target": lambda self: None})())
    entry = {"run": RUN, "kind": "relay", "what": "GET https://r.example.org/x", "time": "2026-12-10T10:00:00Z",
             "actions": ["allow-guard"], "guard": {"category": "relays", "host": "r.example.org", "value": "allow",
                                                    "key": "relays@r.example.org"}, "count": 1}
    section.entries = [entry]
    section.show_entries()
    section.table.selectRow(0)
    assert section.allow_guard.isEnabled() and not section.allow_run.isEnabled()
    assert "relays@r.example.org=allow" in AS.why_text(entry) and "Allow this…" in AS.why_text(entry)
    section.allow_guard.click()
    opened_window = TW.WINDOWS[("local", RUN)]
    assert wait(lambda: opened_window.reading is None and sai.asked, 20)
    assert opened_window.boxes["relays"].currentData() == "allow" and opened_window.hosts() == ["r.example.org"]
    opened_window.timer.stop()
    opened_window.close()
    assert AS.kind_label("proxy-request") == "A proxy request" and AS.kind_label("embedded-url") == "A URL in a request"
    assert AS.kind_label("relay") == "A relay service" and AS.kind_label("exfil") == "An exfiltration service"
    assert AS.kind_label("malformed") == "A malformed request" and AS.kind_label("test-action") == "A security test pattern"
    covered = {kind for kinds, _ in AS.blocked_filters() if kinds for kind in kinds}
    assert {"proxy-request", "embedded-url", "relay", "exfil", "test-action", "malformed"} <= covered


def test_allow_this_for_a_security_test_pattern_opens_its_row_preselected(window, monkeypatch, wait):  # noqa: F811
    sai = FakeSai(decide={"sqli@app.example.org": "allow+except=destructive-sql"})
    section = AS.BlockedSection(sai, type("Header", (), {"runs": {}, "records": lambda self: [], "run": lambda self: None,
                                                        "remote_target": lambda self: None})())
    entry = {"run": RUN, "kind": "test-action", "what": "GET http://app.example.org/x?id=1;DROP TABLE t",
             "time": "2026-12-10T10:00:00Z", "actions": ["allow-guard"], "count": 1,
             "guard": {"category": "sqli", "host": "app.example.org", "value": "allow", "key": "sqli@app.example.org"}}
    section.entries = [entry]
    section.show_entries()
    section.table.selectRow(0)
    assert section.allow_guard.isEnabled()
    why = AS.why_text(entry)
    assert "security test pattern" in why and "sqli@app.example.org" in why and "Allow this…" in why
    section.allow_guard.click()
    opened_window = TW.WINDOWS[("local", RUN)]
    assert wait(lambda: opened_window.reading is None and sai.asked, 20)
    assert wait(lambda: opened_window.boxes["sqli"].currentData() == "allow" and opened_window.hosts() == ["app.example.org"], 20)
    assert not opened_window.ticks["sqli"].isChecked()  # (the plain allow: that is what lifts it)
    opened_window.timer.stop()
    opened_window.close()


class OldHostSai(FakeSai):
    """A host's sandbox-ai before 0.2.76: `approvals kinds` has no forbidden/max_scope in its JSON, and refuses a kind it
    does not know in the words of its usage."""

    def host_run(self, host, *args, timeout=120, **more):
        args = list(args)
        self.asked.append((host, args))
        if args[:2] == ["net", "show"]:
            return 0, json.dumps(SHOWN), ""
        if args[:2] == ["approvals", "kinds"]:
            if any("=" in a for a in args[3:]):
                return 1, "", ("sandbox-ai approvals: sqli=allow: CATEGORY=VALUE with CATEGORY one of young-packages, "
                               "new-packages, pushes or pushes@HOST (a DNS name in lower case) and VALUE ask, allow or deny")
            return 0, json.dumps({"decide": {}, "answered": 0}), ""
        return 0, "", ""


def test_a_host_older_than_0_2_76_is_told_to_update_and_nothing_is_sent_to_it(opened):
    """Final review B: the window of a run on a host without the URL guard's decisions read its list as if it had them and
    ended at Apply in the words of the old usage line ("CATEGORY=VALUE with CATEGORY one of young-packages ...")."""
    window, sai = opened(OldHostSai(), host="ct1")
    assert widgets.fix_of(window.apply_button) and widgets.fix_of(window.keep_button)
    text = window.notice.text() + " " + window.apply_button.toolTip()
    assert "ct1" in text and "0.2.76" in text, text
    assert backend.too_old_said(window.notice.text()) == ("ct1", False)  # (its update button: update_offer)
    from PySide6.QtWidgets import QPushButton
    update = window.findChild(QPushButton, "update_button")
    assert update is not None and update.isVisibleTo(window) and update.text() == "Update sandbox-ai on ct1"
    choose(window, "sqli", "allow")
    window.send()
    assert sai.sent() == [], "nothing goes to a host that cannot take it"


def test_enter_in_a_field_does_not_press_the_pentest_preset(opened, qapp):
    """The window has no accept button: Enter in the hosts field, a choice or a tick box pressed the first button of the
    row (the Pentest preset), which overwrote the choices; a button takes its own Enter."""
    from PySide6.QtTest import QTest
    window, _sai = opened()
    window.show()
    qapp.processEvents()
    for target in (window.extra, window.boxes["sqli"], window.understood, window.host_list):
        target.setFocus()
        qapp.processEvents()
        QTest.keyClick(target, Qt.Key.Key_Return)
        assert window.boxes["sqli"].currentData() == "default", type(target).__name__
        assert window.boxes["embedded-urls"].currentData() == "default", type(target).__name__
    window.preset.setFocus()
    qapp.processEvents()
    QTest.keyClick(window.preset, Qt.Key.Key_Return)
    assert window.boxes["sqli"].currentData() == "allow", "Enter on the preset button presses it"
