"""Dead-end round R25 (network, approvals, secrets, logins; pass 3) in the app: an API key of the Claude Console typed
into the Claude setup token's dialog. Before, sandbox-ai's refusal named the commands to type (secrets set
ANTHROPIC_KEY, then --api-key ...) and the key had to be pasted again; now one question - Keep it as ANTHROPIC_KEY - and
it is kept under the name free there. The app's own dialog and question run (answered here), its backend runs the real
sandbox-ai."""
import os
from pathlib import Path
import subprocess
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, session_login_switch as S, widgets  # noqa: E402

REPO = Path(os.environ.get("SANDBOX_AI_HOME") or Path(__file__).resolve().parents[3])
API_KEY = "sk-ant-api03-" + "f" * 40


def wait_for(qapp, condition, seconds=90):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.05)
    return condition()


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    for key, folder in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state"),
                        ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(key, str(tmp_path / folder))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setenv("SANDBOX_AI_NO_UPDATE_CHECK", "1")
    return tmp_path


def relay(name):
    return subprocess.run([str(REPO / "sandbox-ai"), "secrets", "relay", name], capture_output=True, text=True,
                          timeout=60).stdout


def test_the_refusal_the_app_reads_is_the_one_sandbox_ai_says(isolated):
    done = subprocess.run([str(REPO / "sandbox-ai"), "login", "claude", "--setup-token"], input=API_KEY + "\n",
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 1
    assert S.API_KEY_SAID.search(done.stderr).group(1) == "ANTHROPIC_KEY", done.stderr


def test_an_api_key_typed_as_the_setup_token_is_kept_as_a_secret_after_one_question(isolated, qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])

    def typed(dialog):
        dialog.value.setText(API_KEY)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(S.TokenDialog, "exec", typed)
    page = QtWidgets.QWidget()
    page.sai = backend.SandboxAI()
    message = QtWidgets.QLabel()
    assert S.keep_token(page, page.sai, "local", kept=None, message=message)
    assert wait_for(qapp, lambda: "ANTHROPIC_KEY kept" in message.text()), (message.text(), widgets.SHOWN)
    asked = [text for _title, text, _details in widgets.SHOWN]
    assert any("Keep it as the secret ANTHROPIC_KEY instead?" in text for text in asked), asked
    assert relay("ANTHROPIC_KEY") == API_KEY + "\n"
    # a second key: the next free name, the first one kept as it is
    monkeypatch.setattr(S.TokenDialog, "exec", lambda dialog: (dialog.value.setText(API_KEY.replace("f", "e")),
                                                               QtWidgets.QDialog.DialogCode.Accepted)[1])
    message.clear()
    assert S.keep_token(page, page.sai, "local", kept=None, message=message)
    assert wait_for(qapp, lambda: "ANTHROPIC_KEY_2 kept" in message.text()), (message.text(), widgets.SHOWN)
    assert relay("ANTHROPIC_KEY") == API_KEY + "\n"
    widgets.ThreadCall.wait_all(30)
    page.deleteLater()
