"""A newer image (user 2026-12-26: "wann wird ein neues claude image generell genommen? im idealfall immer wenn ein
neues vorhanden ist"): a running session keeps the image it started with - never restarted unasked - but `sandbox-ai
list --json` marks it ("older_image": true). Its row on the Sessions page says "newer image" (its tooltip how to take
it), the Restart button becomes Restart with it - the one restart question, then `sandbox-ai resume NAME --restart`
on the session's host (here another host: remote parity) - and a terminal tab's menu says it too."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, restart_question as RQ  # noqa: E402
from test_remote_parity import MADE, SESSION, cleaned, env, sai, sandboxes, synchronous  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
RUN = "wild-dromouse"


@pytest.fixture
def asked(monkeypatch):
    questions = []

    def ask_first(parent, action, title, text, accept, detail=None, details=None, reject=None):
        questions.append((action, text))
        return True
    monkeypatch.setattr(RQ, "ask_first", ask_first)
    monkeypatch.setattr(RQ.team_build, "background", synchronous)
    return questions


def test_the_row_of_a_session_on_an_older_image_says_newer_image(sandboxes):
    page, instance = sandboxes
    instance.record = {**SESSION, "older_image": True}
    row = page.start_row(instance)
    assert "newer image" in row["cells"][6]
    assert "newer image" in row["tip"] and "Restart with it" in row["tip"], row["tip"]
    instance.record = dict(SESSION)
    row = page.start_row(instance)
    assert "newer image" not in row["cells"][6] and "newer image" not in (row["tip"] or "")


def test_restart_with_it_restarts_the_session_on_its_host_after_the_one_question(sandboxes, asked, monkeypatch):
    page, instance = sandboxes
    opened = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: opened.append(argv))
    instance.record = {**SESSION, "older_image": True}
    page.update_buttons()
    assert page.restart_button.label == "Restart with it" and page.restart_button.isEnabled()
    page.restart_button.click()
    assert [action for action, _ in asked] == ["start-restart"]
    assert opened == [["ssh", "-tt", "ct1", "sandbox-ai", "resume", RUN, "--restart"]]
    instance.record = dict(SESSION)
    page.update_buttons()
    assert page.restart_button.label == "Restart"


def test_a_terminal_tab_of_a_session_on_an_older_image_offers_restart_with_the_newer_image():
    from sandbox_ai_app import terminal
    instance = backend.Instance("session", "session:web", "web", session="web", agent="claude", state="running",
                                record={"older_image": True})
    assert terminal.restart_text(instance) == "Restart with the newer image"
    assert terminal.restart_text(backend.Instance("session", "session:web", "web", session="web", agent="claude",
                                                  state="running", record={})) == "Restart"
    assert terminal.restart_text(None) == "Restart"
