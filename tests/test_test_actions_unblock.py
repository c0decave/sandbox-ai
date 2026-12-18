"""Review 3 of the test actions (2026-12-10): never a dead end. Whatever the decisions of a run are, what a security test
action holds back names a decision, and that decision - set for the host the request went to - lets the next request
pass; the precedence of the decisions is one table."""
import random
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402

rt = tp.rt
HOST = "app.example.org"

# (decided, category, host, the key that decides, its value): KIND@HOST > test-actions@HOST > KIND > test-actions > default
PRECEDENCE = [
    ({}, "sqli", HOST, "sqli", "off"),
    ({"sqli": "block"}, "sqli", HOST, "sqli", "block"),
    ({"sqli": "block", "test-actions": "all"}, "sqli", HOST, "sqli", "block"),
    ({"test-actions": "all"}, "sqli", HOST, "test-actions", "report"),
    ({"test-actions": "all"}, "destructive-sql", HOST, "destructive-sql", "off"),
    ({"test-actions": "destructive-sql"}, "destructive-sql", HOST, "test-actions", "allow"),
    ({"test-actions": "all", f"test-actions@{HOST}": "none"}, "sqli", HOST, f"test-actions@{HOST}", "off"),
    ({"sqli": "block", f"test-actions@{HOST}": "all"}, "sqli", HOST, f"test-actions@{HOST}", "report"),
    ({"sqli": "block", f"test-actions@{HOST}": "xss"}, "sqli", HOST, "sqli", "block"),
    ({"sqli": "block", f"sqli@{HOST}": "allow", f"test-actions@{HOST}": "all"}, "sqli", HOST, f"sqli@{HOST}", "allow"),
    ({f"sqli@{HOST}": "block", "sqli": "allow"}, "sqli", HOST, f"sqli@{HOST}", "block"),
    ({f"sqli@{HOST}": "block"}, "sqli", "other.example.org", "sqli", "off"),
    ({"sqli@example.org": "block"}, "sqli", HOST, "sqli@example.org", "block"),  # (a name below it is covered)
    ({"sqli@example.org": "block", f"sqli@{HOST}": "allow"}, "sqli", HOST, f"sqli@{HOST}", "allow"),  # (the longer name wins)
    ({"sqli@example.org": "block", f"test-actions@{HOST}": "all"}, "sqli", HOST, "sqli@example.org", "block"),
    ({"embedded-urls": "block", "test-actions": "all"}, "embedded-urls", HOST, "embedded-urls", "block"),
    ({"test-actions": "all"}, "embedded-urls", HOST, "test-actions", "allow"),
    ({"test-actions": "all"}, "exfil", HOST, "test-actions", "allow-oob"),
    ({"test-actions": "exfil"}, "exfil", HOST, "test-actions", "allow"),
    ({"test-actions": "ssrf", f"embedded-urls@{HOST}": "block"}, "embedded-urls", HOST, f"embedded-urls@{HOST}", "block"),
    ({}, "proxy-requests", HOST, "proxy-requests", "deny"),
    ({"proxy-requests": "allow", f"test-actions@{HOST}": "none"}, "proxy-requests", HOST, f"test-actions@{HOST}", "deny"),
]


@pytest.mark.parametrize("decided,category,host,key,value", PRECEDENCE)
def test_the_precedence_of_the_decisions(decided, category, host, key, value):
    assert rt.guard_scope(decided, category, host) == (key, value)


def test_the_attack_plan_follows_the_same_precedence():
    plan = rt.attack_plan({"sqli": "block", f"test-actions@{HOST}": "all"}, HOST)
    assert plan["sqli"]["base"] == "report" and plan["sqli"]["key"] == f"test-actions@{HOST}"
    assert plan["destructive-sql"]["base"] == "off"
    assert rt.attack_plan({"sqli": "block", f"test-actions@{HOST}": "all"}, "b.example.org")["sqli"]["base"] == "block"


LABELS = [(category, label) for category in rt.ATTACK_CATEGORIES for label in rt.ATTACK_LABELS[category]]
VALUES = ["allow", "report", "ask", "block", "allow+except=destructive-sql", "allow+except=destructive-sql:ask",
          "block+except=destructive-sql", "allow+except=destructive-commands", "ask+except=destructive-commands:ask",
          "block+allow=drop", "block+allow=update-with-where,delete", "ask+allow=put", "report+allow=insert"]
TEST_ACTION_VALUES = ["all", "none", "sqli", "destructive-sql", "xss,destructive-http", "ssrf", "command-injection"]


def random_decisions(rng):
    decided = {}
    for _ in range(rng.randint(0, 6)):
        category = rng.choice([*rt.ATTACK_CATEGORIES, "test-actions"])
        key = category if rng.random() < 0.5 else f"{category}@{rng.choice([HOST, 'example.org', 'other.example.org'])}"
        if category == "test-actions":
            decided[key] = rng.choice(TEST_ACTION_VALUES)
        else:
            value = rng.choice(VALUES)
            try:
                rt.attack_value(category, value)
            except ValueError:
                continue
            decided[key] = value
    return decided


def judge(decided, findings):
    return rt.attack_judge(rt.attack_plan(decided, HOST), findings)


def held(judged):
    return [item for item in judged if item["action"] in ("block", "ask")]


def test_what_a_decision_set_holds_back_is_always_lifted_by_the_decision_the_refusal_names():
    """The user's hard requirement, over thousands of decision sets and findings: the refusal's own advice
    (`KIND@HOST=allow` for each category named) leaves nothing of the same request held."""
    rng = random.Random(20261210)
    checked = 0
    for _ in range(6000):
        decided = random_decisions(rng)
        findings = [{"category": c, "label": label, "where": "query", "param": "q", "encoding": "plain", "excerpt": "x"}
                    for c, label in rng.sample(LABELS, rng.randint(1, 3))]
        refused = held(judge(decided, findings))
        if not refused:
            continue
        checked += 1
        words = rt.attack_unblock(refused, HOST)
        named = re.findall(r"--decide (.*?), or during", words)[0].split(", ")
        lifted = dict(decided)
        for word in named:
            key, _, value = word.partition("=")
            assert rt.decide_known(key) and rt.decide_value_ok(rt.decide_split(key)[0], value), (word, decided)
            lifted[key] = value
        assert held(judge(lifted, findings)) == [], (decided, findings, named)
    assert checked > 500


PRESETS = Path(__file__).resolve().parents[1] / "sandbox" / "presets"


@pytest.mark.parametrize("name,hosts", [("pentest-lab", ["{target}"]), ("artex-pentest", ["{target}", "{domain}"]),
                                        ("cairn-pentest-board", ["{target}", "{domain}"])])
def test_a_pentest_preset_sets_exactly_the_documented_decisions_for_its_scope(name, hosts):
    import json
    preset = json.loads((PRESETS / f"{name}.json").read_text())
    options = preset["options"]
    words = [options[i + 1] for i, option in enumerate(options) if option == "--decide"]
    expected = {}
    for host in hosts:
        expected.update({f"{kind}@{host}": value for kind, value in {"embedded-urls": "allow", "proxy-requests": "allow-inner",
                                                                    **rt.PENTEST_VALUES}.items()})
    expected["canaries"] = "report"  # for the whole run (user 2026-12-18: the pentest presets report canaries, never block)
    assert dict(word.partition("=")[::2] for word in words) == expected and len(words) == len(expected)
    assert any("--decide canaries=report" in note and "never refused" in note for note in preset["notes"])
    shown = {key.replace("{target}", "192.0.2.5").replace("{domain}", "app.example.org"): value
             for key, value in expected.items()}
    assert rt.decide_settings(shown)  # (every word is a value the runtime takes, for the scope's hosts)
    for text in (preset["description"], preset["translations"]["de"]["description"]):
        for word in ("embedded-urls", "proxy-requests=allow-inner", "interactsh", "--decide", "destructive-sql"
                     if False else "DROP", "approvals kinds"):
            assert word in text, (name, word)
    assert "Security test allowances" in preset["description"] and "Freigaben für Sicherheitstests" in \
        preset["translations"]["de"]["description"]
    assert any("exfil=allow-oob" in note for note in preset["notes"])


def test_pentest_burp_sets_only_canaries_report_and_says_why_the_callback_note_is_about_the_agents_own_requests():
    """No security-test pattern (Burp sends the requests and asks first) - its one decision is the canaries' report of
    every pentest preset (user 2026-12-18), and its description and note say so."""
    import json
    preset = json.loads((PRESETS / "pentest-burp.json").read_text())
    options = preset["options"]
    assert [options[i + 1] for i, option in enumerate(options) if option == "--decide"] == ["canaries=report"]
    for text in (preset["description"], preset["translations"]["de"]["description"]):
        assert "--decide sqli" in text and "destructive-sql" in text and "--decide canaries=report" in text
    assert any("--decide canaries=report" in note and "never refused" in note for note in preset["notes"])
    note = next(note for note in preset["notes"] if note.startswith("Blind tests"))
    assert "does not go through this sandbox's connection proxy" in note and "exfil=allow-oob" in note


def test_a_policy_that_forbids_test_actions_does_not_hide_the_decision_that_still_lifts_it():
    """forbid_decide holds back loosening a kind by its own name; forbidding "test-actions" holds back the set. The
    refusal says "only the administrator can" exactly where that is so (decide_forbidden: the same rule)."""
    findings = [{"category": "xss", "label": "script-tag", "where": "query", "param": "q", "encoding": "plain",
                 "excerpt": "<script>"}]
    refused = held(judge({"xss": "block"}, findings))
    assert rt.decide_forbidden(["test-actions"], f"xss@{HOST}", "allow") is None
    assert "--decide xss@app.example.org=allow" in rt.attack_unblock(refused, HOST, ["test-actions"])
    said = rt.attack_unblock(refused, HOST, ["xss"])
    assert "forbids loosening xss" in said and "--decide" not in said and rt.decide_forbidden(["xss"], f"xss@{HOST}", "allow")
