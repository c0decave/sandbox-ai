"""The URL guard in the approvals: the refusal kinds, the decisions the human gives live (approvals kinds), the buttons of its
questions (once, for the run, always = the project file), the policy that forbids loosening, and the test actions model."""
import ast
import json
import re
from pathlib import Path

import pytest

import test_decide_approvals as base
from test_decide_approvals import ap, command, net, rt, sandbox  # noqa: F401  (fixtures)
import sys
from runtime_source import runtime_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sandbox"))
TA = base.load("sandbox_test_actions_guard", "test_actions.py")


def guard_question(category="embedded-urls", rule="embedded-url", host="x.example.org", inner="a.example.org", **more):
    return {"rule": rule, "ruleset": "url-guard", "method": "POST", "host": host, "path": "/p",
            "url": f"https://{host}/p", "reason": "embedded URL asked about: ...", "category": category,
            "guard": {"rule": rule, "host": host, "inner": inner, "allow": f"--decide {category}@{host}=allow", **more}}


# -- the refusal kinds --

@pytest.mark.parametrize("reason,rule,kind", [
    ("proxy request refused: this request asks x to forward it", "proxy-request", "proxy-request"),
    ("embedded URL refused: this request ...", "embedded-url", "embedded-url"),
    ("relay service refused: r.example.org fetches any URL", "relay", "relay"),
    ("exfiltration service refused: w.example.org is a paste site", "exfil", "exfil"),
    ("a malformed request line (one space each, no fragment)", None, "malformed"),
    ("more than one Host header", None, "malformed"),
    ("an incomplete TLS ClientHello, HTTP request line or SSH banner", None, "malformed"),
    ("HTTP/2 without TLS is not supported", None, "malformed"),
    ("neither HTTP nor TLS on port 8080", None, "malformed"),
    ("not HTTP inside TLS on port 443", None, "malformed"),
    ("an incomplete HTTP request line", None, "malformed"),
    ("HTTP/2 was not negotiated", None, "malformed"),
])
def test_the_new_refusals_have_kinds_of_their_own(reason, rule, kind):
    assert ap.refusal_kind(reason, None, rule, "url-guard" if rule else None) == kind
    assert ap.refusal_kind(reason) == kind or rule is not None  # (by the reason alone: all but a named rule's)
    assert kind in ap.BLOCKED_KINDS and "other" in ap.BLOCKED_KINDS


def test_a_question_the_human_denied_stays_denied_not_a_guard_kind():
    assert ap.refusal_kind("not approved (answered)", {"decision": "deny", "reason": "answered"}, "relay",
                           "url-guard") == "denied"


# The proxy's methods that refuse what a client sent and log it with the REASON they are given (or, where parse safety is
# off, relay it raw with that reason): a reason passed to one of them is logged as one written in a dict would be.
REFUSING_METHODS = ("not_http", "raw_or_denied", "unsafe", "bad_request")


def runtime_reasons():
    """Every refusal reason the proxy's code writes as a text (literal, or the start of an f-string), as the sandbox
    would log it - in a record's "reason", or as the reason given to a method that refuses and logs (REFUSING_METHODS) -
    and the ones it takes from an expression (not listed: their texts are tested where they are made). An answer that
    allows ("decision": "allow", the pentest profiles' "all") is no refusal."""
    tree = ast.parse(runtime_source())
    found = []

    def text(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            if node.values and isinstance(node.values[0], ast.FormattedValue):
                return None  # (a reason made from another one, as f"{verdict['reason']} - {note}": tested where made)
            return "".join(part.value if isinstance(part, ast.Constant) else "example.org" for part in node.values)
        return None

    def allows(found_dict):
        return any(isinstance(key, ast.Constant) and key.value == "decision" and isinstance(value, ast.Constant)
                   and value.value == "allow" for key, value in zip(found_dict.keys, found_dict.values))
    classes = [node for node in ast.walk(tree)
               if isinstance(node, ast.ClassDef) and node.name in ("ProxyServer", "ProxyServerExchange")]  # (the split)
    position = {}  # (method -> the place of its "reason" among the arguments a call passes)
    for node in classes:
        for method in node.body:
            if isinstance(method, ast.FunctionDef) and method.name in REFUSING_METHODS:
                position[method.name] = [arg.arg for arg in method.args.args].index("reason") - 1
    assert set(position) == set(REFUSING_METHODS), position
    for node in classes:
        for inner in ast.walk(node):
            if isinstance(inner, ast.Dict) and not allows(inner):
                for key, value in zip(inner.keys, inner.values):
                    if isinstance(key, ast.Constant) and key.value == "reason" and text(value):
                        found.append((inner.lineno, text(value)))
            if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) and \
                    isinstance(inner.func.value, ast.Name) and inner.func.value.id == "self" and inner.func.attr in position:
                at = position[inner.func.attr]
                given = inner.args[at] if len(inner.args) > at else \
                    next((word.value for word in inner.keywords if word.arg == "reason"), None)
                if given is not None and text(given):
                    found.append((inner.lineno, text(given)))
    return found


# The reasons the proxy logs that are no refusal of a request or connection (or are a resource limit of its own): the only
# ones that may stay "other".
NOT_REFUSALS = ("asking is off", "records not written", "more than example.org connections",
                "the server asks for a client certificate: passed through")  # (Pentest Mode's mTLS: it passes, P3)


def test_every_reason_the_proxy_can_log_has_a_kind_other_than_other():
    reasons = runtime_reasons()
    assert len(reasons) >= 10, reasons
    missing = [(line, reason) for line, reason in reasons
               if ap.refusal_kind(reason) == "other" and not reason.startswith(NOT_REFUSALS)]
    assert not missing, missing


# -- what lifts a refusal --

def test_a_refusal_names_the_decision_that_lifts_it_and_the_blocked_entry_carries_it():
    record = {"url": "https://x.example.org/p", "method": "POST", "proxy_request": {"inner_host": "a.example.org"}}
    found = ap.guard_decision("proxy-request", record)
    assert found == {"category": "proxy-requests", "host": "x.example.org", "value": "allow-inner",
                     "key": "proxy-requests@x.example.org",
                     "command": "sandbox-ai approvals kinds RUN proxy-requests@x.example.org=allow-inner"}
    assert ap.guard_decision("relay", {"relay": {"host": "r.example.org"}, "url": "https://r.example.org/"})["key"] == \
        "relays@r.example.org"
    oob = ap.guard_decision("exfil", {"exfil": {"host": "x.oast.example", "category": "oob-callback"}})
    assert oob["value"] == "allow-oob" and oob["key"] == "exfil@x.oast.example"
    assert ap.guard_decision("exfil", {"exfil": {"host": "p.example.org", "category": "paste"}})["value"] == "allow"
    assert ap.guard_decision("rule", record) is None and ap.guard_decision("relay", {}) is None
    entry = ap.blocked_entry("run", "relay", "GET https://r.example.org/", "t", "relay service refused", None, "relay",
                             "url-guard", guard=ap.guard_decision("relay", {"relay": {"host": "r.example.org"}}))
    why = ap.blocked_why(entry)
    # (the entry's run, not RUN: L8-1)
    assert "--decide relays@r.example.org=allow" in why and "approvals kinds run relays@r.example.org=allow" in why
    assert "Security test allowances" in why


# -- live: approvals kinds --

def test_kinds_sets_the_guard_decisions_live_and_lists_them(sandbox):
    status, out, err = command("kinds", "codex-1234abcd", "proxy-requests@a.example.org=allow-inner",
                               "embedded-urls=report", "relays@r.example.org=allow", "exfil=allow-oob")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"proxy-requests@a.example.org": "allow-inner",
                                                    "embedded-urls": "report", "relays@r.example.org": "allow",
                                                    "exfil": "allow-oob"}
    status, out, err = command("kinds", "codex-1234abcd", "test-actions=ssrf,relays", "--json")
    assert status == 0, err
    assert json.loads(out)["decide"]["test-actions"] == "ssrf,relays"
    # the default again drops the key (the run holds the kind's default)
    status, out, err = command("kinds", "codex-1234abcd", "proxy-requests@a.example.org=deny",
                               "test-actions=none")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"embedded-urls": "report", "relays@r.example.org": "allow",
                                                    "exfil": "allow-oob"}


@pytest.mark.parametrize("bad", ["proxy-requests=block", "relays=allow-inner", "embedded-urls=deny", "exfil=report",
                                 "test-actions=nothing", "relays@Bad.example.org=allow", "young-packages@a.example.org=allow"])
def test_kinds_refuses_a_value_the_kind_does_not_take(sandbox, bad):
    status, out, err = command("kinds", "codex-1234abcd", bad)
    assert status == 1 and bad in err
    assert rt.read_decisions(sandbox.proxy_run) in (None, {})


def test_the_policy_forbids_loosening_live_and_says_so(tmp_path):
    decisions = rt.RunDecisions({}, None, None, forbid=["exfil", "test-actions"])
    for request in ({"category": "exfil@w.example.org", "value": "allow"}, {"category": "exfil", "value": "allow-oob"},
                    {"category": "test-actions", "value": "ssrf"}):
        with pytest.raises(ValueError, match="administrator's policy forbids loosening"):
            decisions.control({"action": "set", **request})
    assert decisions.control({"action": "set", "category": "exfil", "value": "deny"})["decide"] == {}  # (never forbidden)
    assert decisions.control({"action": "set", "category": "relays", "value": "allow"})["decide"] == {"relays": "allow"}
    assert decisions.forget_allows() == ["relays"] and decisions.decide == {}


def test_a_run_that_approves_once_does_not_give_a_run_wide_allow(tmp_path):
    decisions = rt.RunDecisions({}, None, None, max_scope="once")
    with pytest.raises(ValueError, match="approves at most once"):
        decisions.control({"action": "set", "category": "relays@r.example.org", "value": "allow"})
    assert decisions.control({"action": "set", "category": "relays@r.example.org", "value": "deny"})["decide"] == {}


# -- the buttons of a question of the guard --

def test_a_guard_question_offers_its_host_for_the_run_for_the_project_and_to_refuse(sandbox):
    sandbox.ask("http", guard_question())
    question = json.loads(next((sandbox.run / "approvals").glob("*.json")).read_text())
    assert ap.guard_question(question) and ap.question_category(question) == "embedded-urls"
    offered = ap.kind_choices(question, {}, widest="always")
    assert [(c["decision"], c["category"], c.get("keep", False)) for c in offered] == [
        ("allow", "embedded-urls@x.example.org", False), ("allow", "embedded-urls@x.example.org", True),
        ("deny", "embedded-urls@x.example.org", False)]
    assert all(c["enabled"] for c in offered)
    capped = ap.kind_choices(question, {}, widest="run")
    assert [c["enabled"] for c in capped] == [True, False, True] and capped[1]["reason"] == "policy"
    assert [c["enabled"] for c in ap.kind_choices(question, {}, widest="once")] == [False, False, True]
    always = next(c for c in ap.choices(question, {}, widest="always") if c["decision"] == "allow" and c["scope"] == "always")
    assert always["enabled"] and always["reason"] == "remembers" and "--decide embedded-urls@x.example.org=allow" in always["why"]
    assert "x.example.org" in ap.describe(question) and "embedded URL" in ap.describe(question)


@pytest.mark.parametrize("category,rule,value,extra", [
    ("proxy-requests", "proxy-request", "allow-inner", {}), ("embedded-urls", "embedded-url", "allow", {}),
    ("relays", "relay", "allow", {}), ("exfil", "exfil", "allow", {"category_of": "paste"}),
    ("exfil", "exfil", "allow-oob", {"category_of": "oob-callback"})])
def test_allowing_a_guard_question_for_its_host_sets_the_decision_and_answers_it(sandbox, category, rule, value, extra):
    result = sandbox.ask("http", guard_question(category, rule, **extra))
    ident = next(iter(sorted(json.loads(p.read_text())["id"] for p in (sandbox.run / "approvals").glob("*.json"))))
    status, out, err = command("allow", ident, "--all-of-kind", "--host")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {f"{category}@x.example.org": value}
    sandbox.asked[0][0].join(5)  # (the request that waited for the answer goes on)
    assert result.get("decision") == "allow"


def test_always_keeps_the_decision_in_the_project_file(sandbox, monkeypatch):
    kept = []
    monkeypatch.setattr(ap, "keep_decisions", lambda record, pairs, out=print: kept.append(pairs) or pairs)
    sandbox.ask("http", guard_question("relays", "relay", host="r.example.org", inner="r.example.org"))
    ident = next(iter(sorted(json.loads(p.read_text())["id"] for p in (sandbox.run / "approvals").glob("*.json"))))
    ap.answer(ident, "allow", "always", out=lambda text: None)
    assert kept == [[("relays@r.example.org", "allow")]]
    answered = json.loads(next((sandbox.run / "approvals").glob("*.answer")).read_text())
    assert answered["decision"] == "allow" and answered["scope"] == "run"


def test_kinds_keep_writes_the_url_guards_decisions_into_the_project_file(sandbox, monkeypatch):
    kept = []
    monkeypatch.setattr(ap, "keep_checked", lambda record, write=False: None)
    monkeypatch.setattr(ap, "keep_decisions", lambda record, pairs, out=print: kept.append(pairs) or pairs)
    status, out, err = command("kinds", "codex-1234abcd", "embedded-urls=allow", "--keep")
    assert status == 0, err
    assert kept == [[("embedded-urls", "allow")]]
    status, out, err = command("kinds", "codex-1234abcd", "pushes=allow", "--keep")
    assert status == 1 and "--keep keeps" in err


# -- the test actions model --

def test_the_model_knows_every_action_and_says_which_have_no_detection():
    detected = {a["id"] for a in TA.ACTIONS if a["detected"]}
    assert detected == set(TA.runtime().TEST_ACTION_KIND) == set(TA.detected_ids())
    assert {a["id"] for a in TA.ACTIONS if not a["detected"]} == set(TA.runtime().TEST_ACTION_FUTURE)
    for action in TA.ACTIONS:
        if action["detected"]:
            assert action["decide"] in TA.runtime().GUARD_VALUES and action["allow"] in TA.runtime().GUARD_VALUES[action["decide"]]
            assert action["default"] and action["values"] and action["detects"] and action["opens"]
        else:
            assert "decide" not in action and "no detection" in action["note"] and action["exceptions"] == []
    assert TA.runtime().TEST_ACTION_ALL == tuple(a["id"] for a in TA.ACTIONS if a["detected"] and a["in_all"])
    assert TA.PENTEST_DECISIONS == {"embedded-urls": "allow", "proxy-requests": "allow-inner"}
    assert TA.PENTEST_PRESET == {**TA.PENTEST_DECISIONS, "sqli": "allow+except=destructive-sql", "xss": "allow",
                                 "path-traversal": "allow", "command-injection": "allow+except=destructive-commands",
                                 "destructive-http": "ask", "destructive-sql": "block"}


def test_the_state_of_the_actions_under_the_runs_decisions():
    states = {a["id"]: a for a in TA.state({"embedded-urls@t.example.org": "allow", "exfil": "allow-oob",
                                            "test-actions": "relays"})}
    assert states["ssrf"]["state"] == "hosts" and states["ssrf"]["hosts"] == ["t.example.org"]
    assert states["relays"]["state"] == "allowed" and states["oob-callback"]["state"] == "allowed"
    assert states["exfil"]["state"] == "default" and states["proxy-requests"]["state"] == "default"
    assert TA.runtime().TEST_ACTION_FUTURE == () and all(a["detected"] for a in TA.ACTIONS)  # (every one is detected now)
    # the attack patterns: allow and report are "allowed", ask and block "held", a value's modifiers do not matter
    states = {a["id"]: a["state"] for a in TA.state({"sqli@t.example.org": "allow+except=destructive-sql",
                                                     "destructive-sql": "block", "xss": "report",
                                                     "destructive-http@t.example.org": "ask"})}
    assert states["sqli"] == "hosts" and states["destructive-sql"] == "held" and states["xss"] == "allowed"
    assert states["destructive-http"] == "held" and states["path-traversal"] == "default"
    assert TA.state({"test-actions": "xss,sqli"})[-1]["state"] == "default"  # (destructive-sql: named on purpose only)
    assert {a["id"]: a["state"] for a in TA.state({"test-actions": "xss,sqli"})}["xss"] == "allowed"


def test_settings_for_a_selection_of_actions():
    assert TA.settings_for(["ssrf", "proxy-requests"], ["a.example.org", "b.example.org"]) == {
        "embedded-urls@a.example.org": "allow", "proxy-requests@a.example.org": "allow-inner",
        "embedded-urls@b.example.org": "allow", "proxy-requests@b.example.org": "allow-inner"}
    assert TA.settings_for(["oob-callback", "xss"]) == {"exfil": "allow-oob", "xss": "allow"}
    assert TA.settings_for(["oob-callback", "exfil"]) == {"exfil": "allow"}
    assert TA.settings_for(["xss", "sqli"], ["a.example.org"]) == {"xss@a.example.org": "allow",
                                                                    "sqli@a.example.org": "allow"}
