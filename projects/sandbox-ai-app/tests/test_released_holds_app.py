"""User 2026-11-27: do the IPs and names released in the app really stay released? The Approvals page's buttons end to
end: each click runs the real `sandbox-ai approvals allow ID --scope SCOPE` (this checkout's), whose answer the run's
real supervisor applies (tests/released_holds_harness.py: its broker, firewall rules, connection proxy) - and what
holds afterwards is what the button's label and its note after the answer say."""
import json
from pathlib import Path
import sys
import threading

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, pages, short_notices, widgets  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests"))
from released_holds_harness import CDN4, Sandbox, ap  # noqa: E402


@pytest.fixture
def box(tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(short_notices, "SHOWN", [])
    for name, sub in (("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    # A question waits long enough for the app's answer (a sandbox-ai command of its own).
    sandbox = Sandbox(tmp_path, monkeypatch, timeout=40)
    yield sandbox
    sandbox.close()


@pytest.fixture
def page(qapp, box):
    made = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    yield made
    made.timer.stop()
    made.blocked.timer.stop()
    made.deleteLater()


def asked(box, page, wait, port):
    """A connection of the agent to CDN4:PORT that waits for its question: (its thread, its result, the question)."""
    seen = {q["id"] for q in box.questions()}
    result = {}
    client = box.open(CDN4, port)
    thread = threading.Thread(target=lambda: result.update(echo=box.talk(client)), daemon=True)
    thread.start()
    question = None

    def shown():
        nonlocal question
        question = box.wait_question(seen, "connect", wait=0.1)
        page.poll()
        return question is not None and any(pages.row_key(page.open, r)[2] == question["id"]
                                            for r in range(page.open.rowCount()))
    assert wait(shown, 20)
    row = next(r for r in range(page.open.rowCount()) if pages.row_key(page.open, r)[2] == question["id"])
    page.open.clearSelection()
    page.open.selectRow(row)
    return thread, result, question, client


@pytest.mark.parametrize("button, scope", [("allow_button", "once"), ("allow_run_button", "run"),
                                           ("allow_always_button", "always")])
def test_each_allow_button_releases_what_its_label_says_in_the_running_sandbox(box, page, wait, button, scope):
    thread, result, question, client = asked(box, page, wait, 8443)
    getattr(page, button).click()
    thread.join(60)
    client.close()
    assert result.get("echo") == b"echo:hello\n", "the connection that waited passes"
    answer = json.loads((box.dir / "approvals" / f"{question['id']}.answer").read_text())
    assert answer["scope"] == scope
    assert wait(lambda: page.message.text() == pages.answered_note("allow", scope), 30)
    again = box.attempt(CDN4, 8443)
    if scope == "once":
        assert again[0] == "refused" and again[1] is not None, "Allow once: the next connection asks again"
        assert not box.proxy_allows(CDN4, 8443)
    else:
        assert again == ("pass", None), "for this run: no question again"
        assert box.firewall(CDN4, 8443) and box.proxy_allows(CDN4, 8443)
    remembered = ap.approved_for(box.workspace)["tcp"]
    assert remembered == ([f"{CDN4}:8443"] if scope == "always" else [])


def test_the_allowed_now_revoke_closes_an_approval_and_its_next_connection_is_asked_again(box, page, wait):
    """Allowed now > Revoke... runs `sandbox-ai net revoke RUN --allow-tcp ...`: an approval for the run is taken back
    in the firewall, the proxy and the run's decisions - the next connection is asked (it was refused unasked)."""
    thread, result, question, client = asked(box, page, wait, 8443)
    page.allow_run_button.click()
    thread.join(60)
    client.close()
    status, out, err = page.sai.call("net", "revoke", box.record["run"], "--allow-tcp", f"{CDN4}:8443", timeout=90)
    assert status == 0, err
    assert not box.firewall(CDN4, 8443) and not box.proxy_allows(CDN4, 8443)
    result, again = box.attempt(CDN4, 8443)
    assert result == "refused" and again is not None and again["id"] != question["id"]
