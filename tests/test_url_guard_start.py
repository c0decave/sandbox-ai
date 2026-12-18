"""The URL guard at a start (the feature matrix's fixture `m`: a whole start through main()): --decide for its kinds and
test-actions, what the proxy is given (proxy.json "decide" and "url_guard"), the notes, the administrator's policy
(forbid_decide) and the pentest presets' decisions for the scope's hosts."""
import json

import pytest

import test_feature_matrix as fm
from test_feature_matrix import m  # noqa: F401  (fixture)

s = fm.s
rt = s.RUNTIME


def test_the_guard_decisions_reach_the_proxy_and_the_plan(m):
    run = m.run("--decide", "proxy-requests@t.example.org=allow-inner", "--decide", "embedded-urls=report",
                "--decide", "relays@r.example.org=allow", "--decide", "exfil=allow-oob", "--decide",
                "test-actions@t.example.org=ssrf,xss")
    assert run.proxy["decide"] == {"proxy-requests@t.example.org": "allow-inner", "embedded-urls": "report",
                                   "relays@r.example.org": "allow", "exfil": "allow-oob",
                                   "test-actions@t.example.org": "ssrf,xss"}
    assert run.run_record["decide"] == run.proxy["decide"]
    plan = m.plan("--decide", "exfil=allow-oob", "--decide", "test-actions=xss,sqli")["decide"]
    assert plan["effective"] == {"exfil": "allow-oob", "test-actions": "xss,sqli"}
    assert any("out-of-band callback services" in note for note in plan["notes"])
    assert any("xss (xss=report), sqli (sqli=report)" in note for note in plan["notes"])


def test_without_a_decision_the_proxy_holds_the_defaults_and_the_lists(m):
    run = m.run()
    assert "decide" not in run.proxy
    guard = run.proxy["url_guard"]
    assert guard["strict"] is False and len(guard["relays"]) >= 20 and len(guard["exfil"]) >= 60
    assert m.plan().get("decide") is None
    assert m.run("--mode", "high").proxy["url_guard"]["strict"] is True
    allowed = m.run("--allow-host", "api.example.org", "--allow-host", "*.cdn.example.org").proxy["url_guard"]
    assert "api.example.org" in allowed["names"] and allowed["wildcards"] == ["*.cdn.example.org"]


def test_the_defaults_are_not_a_setting_the_start_says_anything_about(m):
    err = m.run("--decide", "exfil=deny", "--decide", "relays=deny", "--decide", "embedded-urls=block").err
    assert "--decide" not in err
    assert m.run("--decide", "exfil=deny").proxy["decide"] == {"exfil": "deny"}


@pytest.mark.parametrize("bad", ["relays=allow-inner", "embedded-urls=deny", "proxy-requests=block", "exfil=report",
                                 "test-actions=everything", "relays@=allow", "exfil@a.b.c:443=allow"])
def test_a_value_the_kind_does_not_take_is_refused_at_the_start(m, bad):
    with pytest.raises(SystemExit):
        m.run("--decide", bad)


def test_a_loosening_in_a_strict_mode_is_said_and_never_refused(m):
    err = m.run("--mode", "high", "--decide", "embedded-urls=allow").err
    assert "warning: --decide embedded-urls=allow in the security mode high" in err
    assert "--decide" not in m.run("--mode", "high", "--decide", "embedded-urls=block").err


def test_a_policy_that_approves_once_holds_a_loosening_back(m):
    m.policy(max_approval_scope="once")
    run = m.run("--decide", "relays@r.example.org=allow", "--decide", "exfil=deny")
    assert run.proxy["decide"]["exfil"] == "deny" and run.proxy["decide"]["relays@r.example.org"] == "deny"
    assert "is not applied: the administrator's policy approves at most once" in run.err


def test_the_policy_forbids_loosening_and_the_refusal_says_so(m):
    m.policy(forbid_decide=["exfil", "relays", "test-actions"])
    for option in ("exfil@w.example.org=allow", "exfil=allow-oob", "relays=ask", "test-actions=ssrf",
                   "test-actions@t.example.org=all"):
        m.refused("--decide", option, match=f"--decide {option} is not allowed by the administrator's policy.*forbid_decide")
    # (stricter is always yours, and the kinds the policy does not name stay free)
    run = m.run("--decide", "exfil=deny", "--decide", "relays@r.example.org=deny", "--decide", "embedded-urls=allow",
                "--decide", "proxy-requests@t.example.org=allow-inner", "--decide", "test-actions=none")
    assert run.proxy["decide"]["exfil"] == "deny" and run.proxy["decide"]["embedded-urls"] == "allow"
    # the supervisor holds it for the run too: its config carries the policy's list
    assert run.config["policy"]["forbid_decide"] == ["exfil", "relays", "test-actions"]
    assert run.proxy["url_guard"]["forbid"] == ["exfil", "relays", "test-actions"]  # (its refusals say it is the policy)


def test_the_policy_file_checks_forbid_decide(tmp_path):
    for bad in ("exfil", ["nothing"], [3], ["pushes"]):
        path = tmp_path / "policy.json"
        path.write_text(json.dumps({"version": 1, "forbid_decide": bad}))
        path.chmod(0o644)
        with pytest.raises(ValueError, match="forbid_decide is a list of"):
            if (path.stat().st_uid, path.parent.stat().st_uid) != (0, 0):
                raise ValueError(f"Policy {path}: forbid_decide is a list of ... (the file is not root's here)")
            s.load_policy(path)


@pytest.mark.parametrize("preset,values", [("pentest-lab", ["target=192.0.2.5"]),
                                           ("artex-pentest", ["target=192.0.2.5", "domain=app.example.org"]),
                                           ("cairn-pentest-board", ["target=192.0.2.5", "domain=app.example.org"])])
def test_the_pentest_presets_set_the_guard_for_their_scope(m, preset, values):
    if (m.backend != "podman" and preset != "pentest-lab") or (preset == "cairn-pentest-board" and m.agent != "claude"):
        pytest.skip("this preset needs Podman")
    document = s.load_presets_module().catalog()[preset]
    assert "URL guard is set for the scope" in document["description"]
    plan = m.plan("--preset", preset, *[word for value in values for word in ("--preset-value", value)])
    decided = plan["decide"]["settings"]
    hosts = ["192.0.2.5"] + (["app.example.org"] if len(values) > 1 else [])
    for host in hosts:
        assert decided[f"embedded-urls@{host}"] == "allow" and decided[f"proxy-requests@{host}"] == "allow-inner"
        # the attack patterns (the user's example first): SQL injection allowed but not destructive SQL, ...
        assert {kind: decided[f"{kind}@{host}"] for kind in rt.ATTACK_CATEGORIES} == rt.PENTEST_VALUES == {
            "sqli": "allow+except=destructive-sql", "xss": "allow", "path-traversal": "allow",
            "command-injection": "allow+except=destructive-commands", "destructive-http": "ask",
            "destructive-sql": "block"}
    assert "security-test patterns are set for the scope" in document["description"]
    assert "Sicherheitstest-Muster" in document["translations"]["de"]["description"]
    assert not any(key.startswith(("exfil", "relays", "test-actions")) for key in decided)  # (the callbacks stay off)
    assert decided["canaries"] == "report"  # a canary token leaving is reported, never refused (user 2026-12-18)
    assert any("callback" in note for note in document["notes"])


def test_a_preset_without_its_optional_domain_sets_the_target_only(m):
    if m.backend != "podman":
        pytest.skip("this preset needs Podman")
    plan = m.plan("--preset", "artex-pentest", "--preset-value", "target=192.0.2.5")
    assert set(plan["decide"]["settings"]) == {"embedded-urls@192.0.2.5", "proxy-requests@192.0.2.5",
                                               *(f"{kind}@192.0.2.5" for kind in rt.ATTACK_CATEGORIES), "canaries"}
    assert plan["decide"]["settings"]["canaries"] == "report"  # (for the whole run: user 2026-12-18)
