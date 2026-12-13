"""The decision kind untrusted-certs in the approvals (user 2026-12-12): set live (approvals kinds RUN untrusted-certs@HOST=VALUE,
--keep into the project file), held back by the administrator's policy (forbid_decide) like the URL guard's kinds, offered as
the answer of a question (allow for this run / always (the project) / refuse), and the Blocked list's entry of a refused
certificate (what failed, the lifts: allow, trust a CA, pass unopened)."""
import json
import sys
from pathlib import Path

import pytest

import test_decide_approvals as base
from test_decide_approvals import ap, command, net, rt, sandbox  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sandbox"))
RUN = "codex-1234abcd"


def certificate_question(host="grid-test.oti.run"):
    return {"rule": "untrusted-certs", "ruleset": "url-guard", "method": "TLS", "host": host, "path": "/",
            "url": f"https://{host}/", "reason": f"the certificate of {host} is not trusted (self-signed)",
            "category": "untrusted-certs",
            "guard": {"rule": "untrusted-certs", "host": host, "inner": host, "why": "self-signed",
                      "allow": f"--decide untrusted-certs@{host}=allow"}}


def test_kinds_sets_untrusted_certs_live_per_host_and_for_the_run(sandbox):
    status, out, err = command("kinds", RUN, "untrusted-certs@grid-test.oti.run=allow", "untrusted-certs=ask")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"untrusted-certs@grid-test.oti.run": "allow", "untrusted-certs": "ask"}
    status, out, err = command("kinds", RUN, "--json")
    assert json.loads(out)["decide"]["untrusted-certs"] == "ask"
    assert json.loads(out)["decide"]["untrusted-certs@grid-test.oti.run"] == "allow"
    # the default again (deny: the failure is mirrored) drops the keys
    status, out, err = command("kinds", RUN, "untrusted-certs@grid-test.oti.run=deny", "untrusted-certs=default")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) in (None, {})


@pytest.mark.parametrize("bad", ["untrusted-certs=allow-inner", "untrusted-certs=block", "untrusted-certs@Bad.Host=allow"])
def test_kinds_refuses_what_the_kind_does_not_take(sandbox, bad):
    status, out, err = command("kinds", RUN, bad)
    assert status == 1 and bad in err
    assert rt.read_decisions(sandbox.proxy_run) in (None, {})


def test_the_policy_forbids_loosening_it_like_the_url_guard_s_kinds(sandbox, tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "policy_forbid_decide", lambda: ["untrusted-certs"])
    status, out, err = command("kinds", RUN, "untrusted-certs@x.example.org=allow")
    assert status == 1 and "forbid_decide" in err and "untrusted-certs" in err
    status, out, err = command("kinds", RUN, "untrusted-certs@x.example.org=deny")  # (a stricter value is still yours)
    assert status == 0, err
    assert rt.decide_forbidden(["untrusted-certs"], "untrusted-certs@x.example.org", "ask") == "untrusted-certs"


def test_the_start_takes_the_decision_and_the_policy_file_names_it():
    launcher = net.launcher()
    assert launcher.RUNTIME.decide_known("untrusted-certs@grid-test.oti.run")
    assert "untrusted-certs" in launcher.DECIDE_FORBIDDABLE
    args = launcher.parse_args(["claude", "--no-config", "--decide", "untrusted-certs@grid-test.oti.run=allow"])
    assert args.decide == ["untrusted-certs@grid-test.oti.run=allow"]
    with pytest.raises(SystemExit):
        launcher.parse_args(["claude", "--no-config", "--decide", "untrusted-certs=maybe"])


def test_a_certificate_question_offers_its_host_for_the_run_for_the_project_and_to_refuse(sandbox):
    sandbox.ask("http", certificate_question())
    question = json.loads(next((sandbox.run / "approvals").glob("*.json")).read_text())
    assert ap.guard_question(question) and ap.question_category(question) == "untrusted-certs"
    offered = ap.kind_choices(question, {}, widest="always")
    assert [(c["decision"], c["category"], c.get("keep", False)) for c in offered] == [
        ("allow", "untrusted-certs@grid-test.oti.run", False), ("allow", "untrusted-certs@grid-test.oti.run", True),
        ("deny", "untrusted-certs@grid-test.oti.run", False)]
    assert "the untrusted certificate of grid-test.oti.run" in offered[0]["label"]
    assert "--decide untrusted-certs@grid-test.oti.run=allow" in offered[0]["why"]


def test_allowing_a_certificate_question_for_its_host_sets_the_decision_and_answers_it(sandbox):
    result = sandbox.ask("http", certificate_question())
    ident = next(iter(sorted(json.loads(p.read_text())["id"] for p in (sandbox.run / "approvals").glob("*.json"))))
    status, out, err = command("allow", ident, "--all-of-kind", "--host")
    assert status == 0, err
    assert rt.read_decisions(sandbox.proxy_run) == {"untrusted-certs@grid-test.oti.run": "allow"}
    sandbox.asked[0][0].join(5)
    assert result.get("decision") == "allow"


def test_the_blocked_list_says_why_and_offers_the_lifts(tmp_path):
    """A mirrored certificate: its guard decision, the actions (allow it, trust a CA, pass it unopened); a refused one of a
    host that is always checked: no lift but the CA."""
    log = tmp_path / "logs"
    log.mkdir()
    records = [
        {"time": "2026-12-12T10:00:00Z", "event": "tls-upstream-failed", "host": "grid-test.oti.run",
         "destination": "203.0.113.7:443", "failure": "certificate", "mirrored": True, "why": "self-signed",
         "certificate": {"sha256": "ab" * 32, "issuer": "CN=grid-test.oti.run", "subject": "CN=grid-test.oti.run"},
         "error": "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate"},
        {"time": "2026-12-12T10:00:01Z", "event": "tls-upstream-failed", "host": "api.provider.example",
         "destination": "203.0.113.8:443", "failure": "certificate", "why": "expired",
         "error": "[SSL: CERTIFICATE_VERIFY_FAILED] certificate has expired"}]
    (log / "connections-20261212-100000-codex-1234abcd.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    record = {"run": "codex-1234abcd", "log_dir": str(log), "directory": str(tmp_path / "run")}
    found = [e for e in ap.blocked_of_run("codex-1234abcd", record) if e["kind"] == "certificate"]
    assert len(found) == 2
    mirrored = next(e for e in found if e["certificate_host"] == "grid-test.oti.run")
    assert mirrored["certificate_why"] == "self-signed" and mirrored["mirrored"] is True
    assert mirrored["guard"] == {"category": "untrusted-certs", "host": "grid-test.oti.run", "value": "allow",
                                 "key": "untrusted-certs@grid-test.oti.run",
                                 "command": "sandbox-ai approvals kinds RUN untrusted-certs@grid-test.oti.run=allow"}
    actions = ap.blocked_actions(mirrored, record, widest="always")
    assert "allow-guard" in actions and "trust-ca" in actions and "pass-unopened" in actions
    why = ap.blocked_why(mirrored)
    assert "--decide untrusted-certs@grid-test.oti.run=allow" in why and "--upstream-ca grid-test.oti.run=FILE" in why
    assert "--no-inspect grid-test.oti.run" in why and "no -k needed" in why
    checked = next(e for e in found if e["certificate_host"] == "api.provider.example")
    assert not checked.get("guard") and ap.blocked_actions(checked, record, widest="always") == []
    assert "always checked" in ap.blocked_why(checked) and "--upstream-ca" in ap.blocked_why(checked)
