"""A secret's name that is no environment variable's, in the Credentials page (0.2.91; the user, 2026-12-29: "warum
geht das nicht??? warum 64 digit beschränkung???"): the name field says what is wrong as it is typed and offers the
nearest valid name with one click; Add with such a name asks once (Use NAME) and keeps it under that name; the Edit
dialog's rename does the same - for this machine and for another host. Through the app's real backend and the real
./sandbox-ai (tests/live_fakes.Host); only the questions' answers are given."""
from pathlib import Path
import shutil
import sys
import tempfile

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, credentials_page as C, widgets  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.append(str(ROOT / "tests"))  # (after the app's own tests: conftest.app_tests_first)
from live_fakes import Host  # noqa: E402

BAD = "CLAUDE_OAUTH_TOKEN_alice.example"
GOOD = "CLAUDE_OAUTH_TOKEN_alice_example"


@pytest.fixture
def host(monkeypatch):
    short = Path(tempfile.mkdtemp(prefix="sna-app-", dir="/tmp"))
    host = Host(short / "h")
    host.env.update(SANDBOX_AI_SECRETS="file", SANDBOX_AI_SECRETS_PLAIN="1")
    for key in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
                "PATH", "SANDBOX_AI_SECRETS", "SANDBOX_AI_SECRETS_PLAIN", *(["FAKE_PYTHON"] if host.shimmed else [])):
        monkeypatch.setenv(key, host.env[key])
    yield host
    shutil.rmtree(short, ignore_errors=True)


@pytest.fixture
def page(qapp, host, monkeypatch):
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = C.CredentialsPage(backend.SandboxAI(), lambda *a, **k: None)
    yield page
    page.deleteLater()


def test_the_backend_finds_the_nearest_name_as_sandbox_ai_does():
    sai = backend.SandboxAI()
    assert sai.nearest_secret(BAD) == GOOD and sai.nearest_secret("1PASSWORD") == "_1PASSWORD"
    assert sai.nearest_secret("") is None
    status, _, said = sai.set_secret(BAD, "v4lue")
    assert status == 2 and "environment variable" in said and "at most 64 characters" in said and GOOD in said


def test_the_name_field_says_the_problem_as_it_is_typed_and_takes_the_nearest_with_one_click(page):
    check = page.name_check
    page.name.setText("GOOD_NAME")
    assert check.isHidden()
    page.name.setText(BAD)
    assert not check.isHidden()
    assert "environment variable" in check.problem.text() and "64 characters" in check.problem.text()
    assert check.use.text() == f"Use {GOOD}"
    check.use.click()
    assert page.name.text() == GOOD and check.isHidden()


def test_add_with_such_a_name_asks_once_and_keeps_it_under_the_nearest(page, host, wait, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.name.setText(BAD)
    page.value.setText("v4lue")
    page.set_secret()
    assert any(GOOD in text and "environment variable" in text for _, text, _ in widgets.SHOWN), widgets.SHOWN
    assert page.name.text() == GOOD
    assert wait(lambda: GOOD in host.run("secrets", "list").stdout, 60), page.message.text()


def test_add_declined_keeps_nothing_and_no_box_without_a_way_on(page, host, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.name.setText(BAD)
    page.value.setText("v4lue")
    page.set_secret()
    assert [text for _, text, _ in widgets.SHOWN] == [C.tr(C.NAME_QUESTION, name=BAD, nearest=GOOD)]
    assert page.name.text() == BAD and page.value.text() == "v4lue", "what was typed stays"
    assert "no secrets" in host.run("secrets", "list").stdout


def test_the_edit_dialog_offers_the_nearest_name_and_renames_to_it(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    parent = QtWidgets.QWidget()
    parent.sai = backend.SandboxAI()
    dialog = C.SecretDialog(parent, "OLD_TOKEN", host="ct1")
    dialog.name.setText(BAD)
    assert not dialog.name_check.isHidden() and dialog.name_check.use.text() == f"Use {GOOD}"
    dialog.check_and_accept()
    assert dialog.name.text() == GOOD and dialog.result() == QtWidgets.QDialog.DialogCode.Accepted
    parent.deleteLater()


def test_add_for_another_host_asks_the_same_and_sends_the_nearest_name_there(page, wait, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    sent = []
    monkeypatch.setattr(page, "secret_host_of", lambda: "ct1")
    monkeypatch.setattr(page, "protection_step", lambda host: None)
    monkeypatch.setattr(page.sai, "set_secret", lambda name, value, host="local": sent.append((host, name)) or
                        (0, f"{name} kept (file)", ""))
    page.remote_secrets["ct1"] = []
    page.name.setText(BAD)
    page.value.setText("v4lue")
    page.set_secret()
    assert wait(lambda: sent, 30) and sent == [("ct1", GOOD)]
