"""Review 3 of the test actions (2026-12-10) for the Security test allowances window: what its rows and rule ticks send is
always a value the runtime takes; what it greys is exactly what the policy forbids (runtime.decide_forbidden); the switches
come back as they were when the window opens again - against the answers of the real command (defaults included); a
decision the window cannot show is not undone by an Apply; and every refusal's Allow this… opens the row that lifts it."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import test_actions_window as TW  # noqa: E402
from test_test_actions_window import FakeSai, choose, opened  # noqa: E402,F401

HOME = os.environ.get("SANDBOX_AI_HOME")
pytestmark = pytest.mark.skipif(not HOME, reason="set SANDBOX_AI_HOME")


def runtime():
    spec = importlib.util.spec_from_file_location("runtime_for_review3", Path(HOME) / "sandbox/runtime.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RT = runtime() if HOME else None


class RealSai(FakeSai):
    """FakeSai that answers as `approvals kinds RUN --json` does: every kind listed with its default, hosted keys after them."""

    def host_run(self, host, *args, timeout=120, **more):
        status, out, err = super().host_run(host, *args, timeout=timeout, **more)
        if list(args[:2]) == ["approvals", "kinds"] and status == 0:
            document = json.loads(out)
            listed = {kind: RT.GUARD_DEFAULTS.get(kind, "ask") for kind in RT.DECIDE_CATEGORIES if kind != "test-actions"}
            listed.update({key: value for key, value in sorted(document["decide"].items())})
            document["decide"] = listed
            out = json.dumps(document)
        return status, out, err


def forbidden_by_policy(kind, key, value):
    return RT.decide_forbidden([kind], key, value) is not None


@pytest.mark.parametrize("row", TW.ROWS, ids=[row[0] for row in TW.ROWS])
def test_every_choice_of_every_row_sends_a_value_the_runtime_takes(opened, row):
    window, sai = opened()
    ident, _, kind, values, _, _ = row
    for value, _ in values:
        choose(window, kind, value)
        for ticked in ((False, True) if kind in TW.TICKS else (False,)):
            if kind in window.ticks:
                window.ticks[kind].setChecked(ticked)
            sent = window.row_value(kind)
            word = f"{kind}={sent}"
            assert word in window.words() and f"{kind}@app.example.org={sent}" not in window.words()
            assert sent == "default" or RT.decide_value_ok(kind, sent), word
            # (and as a decision of one host, and the way the command checks it)
            assert RT.decide_known(f"{kind}@app.example.org")
            if sent != "default":
                assert RT.decide_settings({f"{kind}@app.example.org": sent})


def test_a_tick_is_in_the_value_exactly_where_it_goes_with_the_choice(opened):
    window, sai = opened()
    for kind, (word, ids, _, bases) in TW.TICKS.items():
        window.ticks[kind].setChecked(True)
        for base in ("default", "allow", "report", "ask", "block"):
            choose(window, kind, base)
            value = window.row_value(kind)
            assert value == (f"{base}+{word}={ids}" if base in bases else base), (kind, base, value)
            assert window.ticks[kind].isEnabled() == (base in bases)


def test_the_window_greys_exactly_what_decide_forbidden_forbids(opened):
    """For every kind the policy can forbid alone: a choice is greyed when - and only when - the command would refuse it."""
    for forbidden in (*RT.ATTACK_CATEGORIES, "embedded-urls", "proxy-requests", "relays", "exfil", "test-actions"):
        window, sai = opened(FakeSai(forbidden=[forbidden]))
        for ident, _, kind, values, _, _ in TW.ROWS:
            box = window.boxes[kind]
            for index, (value, _) in enumerate(values):
                greyed = not box.model().item(index).isEnabled()
                said = "default" if value == "default" else value
                wanted = said != "default" and forbidden_by_policy(forbidden, f"{kind}@app.example.org", said)
                assert greyed == wanted, (forbidden, kind, value, greyed)
        for kind, tick in window.ticks.items():
            word, ids, _, bases = TW.TICKS[kind]
            choose(window, kind, bases[-1])
            tick.setChecked(True)
            value = f"{bases[-1]}+{word}={ids}"
            # (the tick's own effect: a base the policy greys already cannot be chosen, whatever the tick says)
            wanted = forbidden_by_policy(forbidden, f"{kind}@app.example.org", value) and not forbidden_by_policy(
                forbidden, f"{kind}@app.example.org", bases[-1])
            fits = [base for base in bases if not forbidden_by_policy(forbidden, f"{kind}@app.example.org", base)]
            if fits:
                choose(window, kind, fits[-1])
                assert (not tick.isEnabled()) == forbidden_by_policy(
                    forbidden, f"{kind}@app.example.org", f"{fits[-1]}+{word}={ids}"), (forbidden, kind, fits[-1])
        window.all_switch.setChecked(False)
        assert window.all_switch.isEnabled() == (not forbidden_by_policy(forbidden, "test-actions", "all")), forbidden
        exfil_oob = forbidden_by_policy(forbidden, "exfil@app.example.org", "allow-oob")
        assert window.oob.isEnabled() == (not exfil_oob), forbidden


def test_the_all_switch_and_the_callback_switch_come_back_as_they_were(opened, wait):
    for decide, switch, oob in (({"test-actions": "all"}, True, False), ({"exfil": "allow-oob"}, False, True),
                                ({"test-actions": "all", "exfil": "allow-oob"}, True, True), ({}, False, False)):
        window, sai = opened(RealSai(decide=decide))
        assert (window.all_switch.isChecked(), window.oob.isChecked()) == (switch, oob), decide
        assert window.boxes["exfil"].currentData() in ("default", "deny")
        before = window.words()
        window.all_switch.setChecked(not switch)
        window.all_switch.setChecked(switch)
        assert window.words() == before
    # Apply, then open again: what was applied is what shows
    window, sai = opened(RealSai())
    window.all_switch.setChecked(True)
    window.oob.setChecked(True)
    window.understood.setChecked(True)
    window.apply_button.click()
    assert wait(lambda: sai.sent(), 20)
    assert sai.decide.get("test-actions") == "all" and sai.decide.get("exfil") == "allow-oob"
    again, _ = opened(sai)
    assert again.all_switch.isChecked() and again.oob.isChecked()


def test_a_test_actions_list_the_window_cannot_show_is_not_undone_by_an_apply(opened):
    """test-actions=ssrf,relays (set by --decide or the command): the switch cannot show it; an Apply of another row must not
    send test-actions=none and take it back."""
    window, sai = opened(RealSai(decide={"test-actions": "ssrf,relays"}))
    choose(window, "xss", "report")
    assert not any(word.startswith("test-actions=") for word in window.words())
    window.scope_hosts.setChecked(True)
    window.extra.setText("app.example.org")
    assert not any(word.startswith("test-actions@") for word in window.words())
    window.scope_run.setChecked(True)
    window.all_switch.setChecked(True)  # (the switch chosen: all)
    assert "test-actions=all" in window.words()
    off, _ = opened(RealSai(decide={"test-actions": "all"}))
    off.all_switch.setChecked(False)
    assert "test-actions=none" in off.words()  # (the switch unticked: the set that was shown is ended)
    plain, _ = opened(RealSai())
    assert "test-actions=none" in plain.words()  # (nothing there to hold: a harmless none)


@pytest.mark.parametrize("category,host,value,kind", [
    ("embedded-urls", "app.example.org", "allow", None), ("proxy-requests", "127.0.0.1", "allow-inner", None),
    ("proxy-requests", "127.0.0.1", "allow", None), ("relays", "r.example.org", "allow", None),
    ("exfil", "w.example.org", "allow", None), ("exfil", "x.oast.example", "allow-oob", "oob"),
    ("xss", "juice-shop", "allow", None), ("sqli", "my_app", "allow", None), ("path-traversal", "192.0.2.5", "allow", None),
    ("command-injection", "2001:db8::1", "allow", None), ("destructive-http", "app.example.org", "allow", None),
    ("destructive-sql", "app.example.org", "allow", None)])
def test_allow_this_preselects_the_row_and_the_host_that_lifts_each_refusal(opened, category, host, value, kind):
    start = {"sqli": "allow+except=destructive-sql", "command-injection": "allow+except=destructive-commands",
             "destructive-sql": "block+allow=update-with-where", "destructive-http": "block+allow=put",
             "xss": "block", "path-traversal": "ask"}.get(category)
    window, sai = opened(RealSai(decide={category: start} if start else {}),
                         preselect={"category": category, "host": host, "value": value})
    if kind == "oob":
        assert window.oob.isChecked()
    else:
        assert window.boxes[category].currentData() == value
        if category in window.ticks:
            assert not window.ticks[category].isChecked()  # (the plain value is what lifts a sub-rule)
    assert window.scope_hosts.isChecked() and window.hosts() == [host]
    word = f"{category}@{host}={'allow-oob' if kind == 'oob' else value}"
    assert word in window.words()
    assert RT.decide_known(f"{category}@{host}")
    window.understood.setChecked(True)
    assert window.apply_button.isEnabled()


def test_a_host_scoped_none_ends_a_wider_set_for_that_host_in_the_running_sandbox():
    """The window sends test-actions@HOST=none to take a host out of the run's `all`; the supervisor must keep it."""
    decisions = RT.RunDecisions({"test-actions": "all"}, None, None)
    done = decisions.control({"action": "set", "category": "test-actions@app.example.org", "value": "none"})
    assert done["decide"] == {"test-actions": "all", "test-actions@app.example.org": "none"}
    assert RT.guard_scope(done["decide"], "sqli", "app.example.org") == ("test-actions@app.example.org", "off")
    assert RT.guard_scope(done["decide"], "sqli", "other.example.org")[1] == "report"
    # with no set to end it is no setting (the key is dropped), and the run's none is the default
    plain = RT.RunDecisions({}, None, None)
    assert plain.control({"action": "set", "category": "test-actions@app.example.org", "value": "none"})["decide"] == {}
    assert decisions.control({"action": "set", "category": "test-actions", "value": "none"})["decide"] == {
        "test-actions@app.example.org": "none"}


def test_the_kinds_the_all_switch_loosens_are_the_ones_of_the_runtime():
    assert set(TW.ALL_KINDS) == {RT.TEST_ACTION_KIND[item] for item in RT.TEST_ACTION_ALL}


def test_what_all_covers_is_what_the_policy_holds_back_for_it(opened):
    """A policy that forbids a destructive kind alone leaves the switch free: `all` does not contain it."""
    for forbidden, free in (("destructive-sql", True), ("destructive-http", True), ("sqli", False), ("exfil", False),
                            ("test-actions", False)):
        window, sai = opened(FakeSai(forbidden=[forbidden]))
        assert window.all_switch.isEnabled() == free, forbidden
        assert free == (RT.decide_forbidden([forbidden], "test-actions", "all") is None), forbidden
