"""Happy/sad/edge contracts of the launcher functions of named logins (2026-12-30): a login name, the named login a
process uses (use_login, chosen_login, apply_login with the defaults' "login"), the names kept, a "login" setting's
check, and what a start lacking its named login is told (login_lacking, login_words)."""
import argparse

import pytest

from test_agent_sandbox_contracts import s, scenario  # noqa: F401
from test_agent_sandbox_contracts_02_exit_eof import claude_credentials


@pytest.fixture(autouse=True)
def nothing_chosen(monkeypatch):
    monkeypatch.setattr(s, "CHOSEN_LOGINS", {})


def test_login_name(scenario):
    if scenario == "happy":
        assert s.login_name("work") == "work" and s.login_name(" lab.2 ") == "lab.2"
    elif scenario == "sad":
        for bad in ("../x", "Work", "", "a/b", "x" * 33, "a..b"):
            with pytest.raises(argparse.ArgumentTypeError):
                s.login_name(bad)
    else:  # ("default" is the unnamed login)
        assert s.login_name("default") == "default"


def test_use_login(scenario):
    if scenario == "happy":  # (Claude's name also names its setup token's store)
        s.use_login("work", ["claude"])
        assert s.CHOSEN_LOGINS == {"claude": "work", "claude-setup-token": "work"}
        assert s.auth_store("claude").parts[-3:] == ("named", "claude", "work")
    elif scenario == "sad":
        with pytest.raises(argparse.ArgumentTypeError):
            s.use_login("../x", ["codex"])
        assert s.CHOSEN_LOGINS == {}
    else:  # (None and "default" go back to the unnamed one)
        s.use_login("work", ["codex"])
        s.use_login("default", ["codex"])
        assert s.CHOSEN_LOGINS == {} and s.auth_store("codex").name == "codex"


def test_chosen_login(scenario):
    if scenario == "happy":
        s.use_login("lab", ["codex"])
        assert s.chosen_login("codex") == "lab"
    elif scenario == "sad":
        assert s.chosen_login("codex") is None
    else:
        s.use_login("lab", ["codex"])
        assert s.chosen_login("claude") is None, "another agent keeps its default"


def test_named_logins(scenario, tmp_path):
    if scenario == "happy":
        for name in ("work", "lab"):
            claude_credentials(s.auth_store("claude", name) / ".claude/.credentials.json", 4102444800000)
        assert s.named_logins("claude") == ["lab", "work"]
    elif scenario == "sad":
        assert s.named_logins("qwen") == []
    else:  # (a link or a folder that is no login name is not one)
        folder = s.auth_store() / "named" / "pi"
        folder.mkdir(parents=True)
        (folder / "Bad Name").mkdir()
        (folder / "linked").symlink_to(tmp_path)
        assert s.named_logins("pi") == []


def test_login_setting_problem(scenario):
    if scenario == "happy":
        assert s.login_setting_problem("work") is None and s.login_setting_problem({"claude": "work"}) is None
    elif scenario == "sad":
        assert "login name" in s.login_setting_problem("../x")
        assert "login name" in s.login_setting_problem(5)
    else:
        assert "no login" in s.login_setting_problem({"nothing": "work"})


def test_default_login(scenario):
    if scenario == "happy":
        assert s.default_login({"login": "work"}, "codex") == "work"
        assert s.default_login({"login": {"claude": "lab"}}, "claude") == "lab"
    elif scenario == "sad":
        assert s.default_login(None, "claude") is None and s.default_login({"login": 3}, "claude") is None
    else:
        assert s.default_login({"login": {"claude": "lab"}}, "codex") is None


def test_apply_login(scenario):
    if scenario == "happy":  # (the option wins over the defaults)
        a = argparse.Namespace(agent="claude", login="work")
        assert s.apply_login(a, {"login": "lab"}) == "work" and s.chosen_login("claude") == "work"
    elif scenario == "sad":
        a = argparse.Namespace(agent="claude", login=None)
        assert s.apply_login(a, {}) is None and a.login is None and s.CHOSEN_LOGINS == {}
    else:  # (--login default: the unnamed one, also over the defaults' name)
        a = argparse.Namespace(agent="codex", login="default")
        assert s.apply_login(a, {"login": "lab"}) is None and s.chosen_login("codex") is None
        # an agent --with: the name the project file or the defaults give its agent ({AGENT: NAME}), the file first;
        # a plain name is the lead's alone
        a = argparse.Namespace(agent="codex", login=None, companions=["claude", "opencode"])
        assert s.apply_login(a, {"login": {"claude": "lab", "opencode": "home"}}, {"login": {"claude": "work"}}) is None
        assert (s.chosen_login("claude"), s.chosen_login("opencode"), s.chosen_login("codex")) == ("work", "home", None)
        a = argparse.Namespace(agent="codex", login="team", companions=["claude"])
        assert s.apply_login(a, {}) == "team" and s.chosen_login("claude") is None


def test_login_lacking(scenario):
    if scenario == "happy":
        s.use_login("work", ["codex"])
        assert s.login_lacking("codex", "store", "missing") == "no codex login named work is kept"
    elif scenario == "sad":
        assert s.login_lacking("codex", "host", "missing") == "the host has no codex login"
    else:
        s.use_login("work", ["claude"])
        assert s.login_lacking("claude", "store", "expired") == "the claude login named work expired"


def test_login_words(scenario):
    if scenario == "happy":
        s.use_login("work", ["qwen"])
        assert s.login_words("qwen") == ["sandbox-ai", "login", "qwen", "--name", "work"]
    elif scenario == "sad":
        assert s.login_words("qwen") == ["sandbox-ai", "login", "qwen"]
    else:
        s.use_login("work", ["qwen"])
        assert s.login_words("pi") == ["sandbox-ai", "login", "pi"]
