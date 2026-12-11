"""Network review 2: the web interface answers a question of ANOTHER host on that host (POST /api/hosts/HOST/approvals/ID
-> `sandbox-ai approvals allow|deny ID --scope S` there, over SSH), and says "allowed" only when that command
succeeded: an allow the host's sandbox refused to apply (exit status 1) is an error of the page, never a success; a
question gone there (a restarted run) is an error with its own words. Questions of two hosts never share a key."""
import json
from pathlib import Path

import test_web as tw
from test_web import logged_in  # noqa: F401  (a fixture)

w = tw.w
ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()
ID = "1700000000-4711-1"


def test_an_allow_is_sent_to_the_host_of_the_question_with_its_id_and_scope(logged_in):
    status, out = logged_in("POST", f"/api/hosts/ct1/approvals/{ID}", {"decision": "allow", "scope": "run"})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["approvals", "allow", ID, "--scope", "run"])
    status, out = logged_in("POST", f"/api/hosts/ct2/approvals/{ID}", {"decision": "deny", "scope": "run"})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct2", ["approvals", "deny", ID, "--scope", "run"])
    assert not [host for host, _ in logged_in.runner.calls if host == "local"], "never this machine's sandbox-ai"


def test_an_allow_the_hosts_sandbox_did_not_apply_is_an_error_of_the_page(logged_in):
    why = f"sandbox-ai approvals: {ID}: not allowed - the sandbox did not apply it (could not be applied: nft)"
    logged_in.runner.answers[("approvals", "allow")] = (1, "", why)
    status, out = logged_in("POST", f"/api/hosts/ct1/approvals/{ID}", {"decision": "allow", "scope": "run"})
    assert status == 502 and "did not apply it" in out["error"], (status, out)
    assert "closed" not in out and "output" not in out, "no success shape"


def test_a_question_gone_on_the_host_is_an_error_with_its_own_words(logged_in):
    logged_in.runner.answers[("approvals", "allow")] = (
        1, "", f"sandbox-ai approvals: no open question {ID}; see sandbox-ai approvals list")
    status, out = logged_in("POST", f"/api/hosts/ct1/approvals/{ID}", {"decision": "allow", "scope": "once"})
    assert status == 502 and "no open question" in out["error"], (status, out)


def test_the_rows_of_the_page_are_keyed_by_host_and_id():
    """Two hosts' questions with the same id are two rows, answered each on its host (approvalRow's data-host, the
    path of approvalSend)."""
    assert "function questionKey(q)" in APP
    key = APP.split("function questionKey(q)", 1)[1].split("\n}", 1)[0]
    assert "q.host" in key and "q.id" in key, key
    assert 'hostPath(`/approvals/${encodeURIComponent(q.id)}' in APP and "String(q.host)" in APP.split(
        "async function approvalSend", 1)[1].split("\n}", 1)[0]
