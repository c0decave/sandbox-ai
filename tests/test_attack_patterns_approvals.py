"""The attack patterns in the approvals: the refusal kind "test-action" and the decision that lifts it (the Blocked list's
Allow this...), the buttons of a question, `approvals kinds` setting and listing the values (with +except and +allow) live,
and the administrator's forbid_decide holding back the loosening - never a dead end for anyone else."""
import json

import pytest

from test_decide_approvals import ap, command, net, rt, sandbox  # noqa: F401  (fixtures)
from test_url_guard_approvals import guard_question


def test_a_refusal_of_the_attack_patterns_has_its_own_kind():
    reason = "security test pattern refused: this request to app.example.org carries sqli (tautology, ...)"
    assert ap.refusal_kind(reason, None, "test-action", "url-guard") == "test-action"
    assert ap.refusal_kind(reason) == "test-action"
    assert "test-action" in ap.BLOCKED_KINDS
    asked = "security test pattern asked about: this request"
    assert ap.refusal_kind(asked) == "test-action"


def test_the_blocked_entry_names_the_decision_that_lifts_it():
    record = {"url": "http://app.example.org/x", "method": "GET", "attack_patterns": {
        "host": "app.example.org", "found": [{"category": "destructive-sql", "label": "drop", "action": "block",
                                              "lift": "sqli"}]}}
    found = ap.guard_decision("test-action", record)
    assert found == {"category": "sqli", "host": "app.example.org", "value": "allow", "key": "sqli@app.example.org",
                     "command": "sandbox-ai approvals kinds RUN sqli@app.example.org=allow"}
    own = {"url": "http://app.example.org/x", "attack_patterns": {"host": "app.example.org", "found": [
        {"category": "xss", "label": "script-tag", "action": "block", "lift": "xss"}]}}
    assert ap.guard_decision("test-action", own)["key"] == "xss@app.example.org"
    assert ap.guard_decision("test-action", {"url": "http://app.example.org/"}) is None  # (nothing found recorded: none)
    entry = ap.blocked_entry("run", "test-action", "GET http://app.example.org/x", "t", "security test pattern refused",
                             None, "test-action", "url-guard", guard=found)
    why = ap.blocked_why(entry)
    # (the entry's run named in its command, RUN only where none is known: 6d4a1db64)
    assert "--decide sqli@app.example.org=allow" in why and "approvals kinds run sqli@app.example.org=allow" in why
    assert "approvals kinds RUN" in ap.blocked_why({**entry, "run": None})
    assert "Security test allowances" in why and "security test pattern" in why
    assert ap.blocked_actions(entry, {}, "always") is not None


def test_a_question_of_the_attack_patterns_offers_the_decision_for_its_host():
    question = {"kind": "http", **guard_question("destructive-http", "test-action", "app.example.org", "destructive-http:delete")}
    assert ap.question_category(question) == "destructive-http" and ap.guard_question(question)
    offered = ap.kind_choices(question, {}, widest="always")
    assert [(item["decision"], item["category"]) for item in offered] == [
        ("allow", "destructive-http@app.example.org"), ("allow", "destructive-http@app.example.org"),
        ("deny", "destructive-http@app.example.org")]
    assert ap.guard_value(question, "destructive-http", "allow") == "allow"
    assert ap.guard_value(question, "destructive-http", "deny") == "block"
    assert "DELETE, PUT and PATCH requests to app.example.org" in offered[0]["label"]
    assert "--decide destructive-http@app.example.org=allow" in offered[0]["why"]


def test_kinds_sets_the_values_live_with_their_modifiers_and_lists_them(sandbox):
    status, out, err = command("kinds", "codex-1234abcd", "sqli@app.example.org=allow+except=destructive-sql",
                               "destructive-http=ask", "destructive-sql=block+allow=update-with-where")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {
        "sqli@app.example.org": "allow+except=destructive-sql", "destructive-http": "ask",
        "destructive-sql": "block+allow=update-with-where"}
    status, out, err = command("kinds", "codex-1234abcd", "--json")
    decided = json.loads(out)["decide"]
    assert decided["sqli@app.example.org"] == "allow+except=destructive-sql" and decided["xss"] == "off"
    assert decided["destructive-http"] == "ask"
    # the plain allow takes the exception away (that is how it is lifted), default drops the key
    status, out, err = command("kinds", "codex-1234abcd", "sqli@app.example.org=allow", "destructive-http=default")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"sqli@app.example.org": "allow",
                                                    "destructive-sql": "block+allow=update-with-where"}


@pytest.mark.parametrize("bad", ["sqli=deny", "sqli=allow+except=nothing", "xss=allow+except=destructive-sql",
                                 "destructive-sql=allow+allow=drop", "sqli=ALLOW+", "destructive-http=block+allow=drop"])
def test_kinds_refuses_a_value_that_is_none(sandbox, bad):
    status, out, err = command("kinds", "codex-1234abcd", bad)
    assert status == 1 and bad.split("=")[0] in err
    assert rt.read_decisions(sandbox.proxy_run) in (None, {})


def test_the_policy_forbids_loosening_live_and_says_so():
    decisions = rt.RunDecisions({"destructive-sql": "block"}, None, None, forbid=["destructive-sql", "sqli"])
    for request in ({"category": "destructive-sql", "value": "allow"}, {"category": "destructive-sql@h.example.org",
                                                                          "value": "ask"},
                    {"category": "destructive-sql", "value": "block+allow=insert"}, {"category": "sqli", "value": "allow"},
                    {"category": "test-actions", "value": "sqli"}):
        with pytest.raises(ValueError, match="administrator's policy forbids loosening"):
            decisions.control({"action": "set", **request})
    decisions.control({"action": "set", "category": "destructive-sql", "value": "block"})  # (a stricter value is still yours)
    decisions.control({"action": "set", "category": "xss", "value": "allow"})  # (another kind: free)
    assert rt.decide_forbidden(["sqli"], "test-actions", "all") == "sqli"
    assert rt.decide_forbidden(["sqli"], "test-actions", "none") is None
    assert rt.decide_forbidden(["sqli"], "sqli@h.example.org", "block") is None


def test_the_attack_values_are_known_everywhere_alike():
    assert ap.ATTACK_CATEGORIES == rt.ATTACK_CATEGORIES and ap.DECIDE_CATEGORIES == rt.DECIDE_CATEGORIES
    assert ap.GUARD_CATEGORIES == ("proxy-requests", "embedded-urls", "relays", "exfil", "untrusted-certs", "revocation",
                                 "address-names", "parse-safety", "canaries", *rt.ATTACK_CATEGORIES)
    launcher = net.launcher()
    assert set(rt.ATTACK_CATEGORIES) <= set(launcher.DECIDE_FORBIDDABLE) and launcher.RUNTIME.ATTACK_BASES == rt.ATTACK_BASES


def test_a_switch_to_a_stricter_mode_does_not_take_the_attack_patterns_back():
    decisions = rt.RunDecisions({"sqli": "allow+except=destructive-sql", "embedded-urls": "allow"}, None, None)
    assert decisions.forget_allows() == ["embedded-urls"]
    assert decisions.decide == {"sqli": "allow+except=destructive-sql"}
