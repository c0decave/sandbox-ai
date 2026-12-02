"""A Git login whose secret holds more than the token (2026-11-30: the secret held the whole credential URL
https://USER:TOKEN@github.com, and `git-logins give` said only "does not look like an access token"): the refusal says
what is wrong with it - never the value - and how to keep it right. And `secrets give --env` tells an older
supervisor apart only by its own words, not by any error that happens to contain "op"."""

import argparse
import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


l = load("sandbox_launcher_token_problems", "agent_sandbox.py")
FAKE = "gho_" + "Q" * 36  # (made up: the shape of a GitHub OAuth token)
AT = "@"  # (joined at run time: no source line holds a login URL)


@pytest.mark.parametrize("value", [f"https://25455192:{FAKE}{AT}github.com", f"https://{FAKE}{AT}github.com/",
                                   f"http://user:{FAKE}{AT}localhost:3000/a/b.git"])
def test_a_credential_url_is_said_to_be_one(value):
    problem = l.token_problem(value)
    assert "URL" in problem and "USER:TOKEN@HOST" in problem and FAKE not in problem


def test_a_url_without_a_login_is_said_to_be_a_url():
    problem = l.token_problem("https://github.com/settings/tokens")
    assert problem.startswith("it is a URL") and "@" not in problem


@pytest.mark.parametrize("value", [FAKE, "glpat-" + "a" * 20, "github_pat_11" + "A" * 80])
def test_tokens_have_no_problem(value):
    assert l.token_problem(value) is None


def test_a_secret_holding_a_credential_url_says_why_and_never_the_value(monkeypatch):
    class Store:
        @staticmethod
        def get(name):
            return f"https://25455192:{FAKE}{AT}github.com\n"
    monkeypatch.setattr(l, "load_secret_store_module", lambda: Store)
    credential = {"secret": "GITHUB_c0decave_TOKEN", "url": "https://github.com", "user": "x-access-token"}
    with pytest.raises(ValueError) as caught:
        l.git_token_value(credential, "secret")
    text = str(caught.value)
    assert "does not look like an access token" in text and "URL" in text and FAKE not in text
    assert "sandbox-ai secrets set GITHUB_c0decave_TOKEN" in text


def test_a_host_variable_holding_a_credential_url_says_why(monkeypatch):
    monkeypatch.setenv("SAI_TEST_TOKEN", f"https://25455192:{FAKE}{AT}github.com")
    with pytest.raises(ValueError) as caught:
        l.git_token_value({"env": "SAI_TEST_TOKEN", "url": "https://github.com", "user": "u"}, "env")
    assert "URL" in str(caught.value) and FAKE not in str(caught.value)


@pytest.mark.parametrize("value", [FAKE + "\n", " " + FAKE + " ", FAKE + "\r\n"])
def test_a_host_variable_with_blanks_around_the_token_is_the_token(monkeypatch, value):
    """2026-11-30 review: a variable kept with a line end or blanks around the token was refused with "...: None" (the
    problem found for the stripped token is none); a secret and a file already took the token without them."""
    monkeypatch.setenv("SAI_TEST_TOKEN", value)
    assert l.git_token_value({"env": "SAI_TEST_TOKEN", "url": "https://github.com", "user": "u"}, "env") == FAKE


def test_a_host_variable_that_is_no_token_never_says_none(monkeypatch):
    monkeypatch.setenv("SAI_TEST_TOKEN", "two words here")
    with pytest.raises(ValueError) as caught:
        l.git_token_value({"env": "SAI_TEST_TOKEN", "url": "https://github.com", "user": "u"}, "env")
    assert "None" not in str(caught.value) and "space" in str(caught.value)


se = load("sandbox_secret_env_token_problems", "secret_env_live.py")


@pytest.mark.parametrize("said, restart", [
    ("op must be allow or revoke", True),  # a supervisor before 0.2.52 knows no "secret-env"
    ("the proxy stopped while it was told", False),
    ("--secret-env widens the security mode locked-down of this run", False),
    ("the sandbox did not answer (Connection refused); see sandbox-ai net show", False),
    ("an unknown problem", False),
])
def test_only_an_older_supervisors_own_words_ask_for_a_restart(tmp_path, monkeypatch, said, restart):
    record = {"directory": str(tmp_path), "name": "qtrendr"}
    entry = {"name": "qtrendr"}
    monkeypatch.setattr(se, "checked", lambda *a: None)

    class Launcher:
        printable = staticmethod(str)

        @staticmethod
        def secret_environment(a):
            return {"GH": "value-1"}
    monkeypatch.setattr(se, "launcher", lambda: Launcher)

    def ask(directory, request):
        raise ValueError(said)
    with pytest.raises(se.Refused) as caught:
        se.give_locked(entry, record, "GH", asker=ask)
    assert (caught.value.code == "restart") is restart
    if not restart:
        assert said in str(caught.value)
