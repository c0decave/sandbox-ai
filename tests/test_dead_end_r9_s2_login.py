"""Dead-end round 9, slice 2: `sandbox-ai login give` and `login AGENT --from-session` do what their refusals named
- the login there is none to give (`sandbox-ai login AGENT`, then the give), a stopped run (its start again, which
takes the login), a central login of another account (replaced after a No-first question) - asked once on a
terminal; without one the refusals stand, with their lines."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_session_login import (args, central_store, claude_files, codex_files, isolated, kept, put,  # noqa: E402,F401
                                running, sl)


def on_terminal(monkeypatch, answers, ran=None, effect=None):
    fixes = sl.inspect().module("fixes")
    asked, queue = [], list(answers)
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or queue.pop(0))

    def run_one(command, terminal=False):
        (ran if ran is not None else []).append(command)
        if effect:
            effect(command)
        return 0, []
    monkeypatch.setattr(fixes, "run_one", run_one)
    return asked


def test_a_give_without_a_central_login_logs_in_first_and_gives_it(tmp_path, running, monkeypatch):
    kept(tmp_path, "alpha", "codex", files={})
    running("alpha")
    with pytest.raises(ValueError, match=r"no central codex login is stored \(sandbox-ai login codex\)"):
        sl.cli_give(["alpha", "--yes"], out=lambda line: None)
    ran = []
    asked = on_terminal(monkeypatch, [""], ran, lambda command: put(central_store(tmp_path, "codex"), codex_files()))
    said = []
    assert sl.cli_give(["alpha", "--yes"], out=said.append) == 0
    assert ran == [["sandbox-ai", "login", "codex"]] and asked[0].endswith("[Y/n]")
    assert "log in codex (then it is given) now (" in asked[0]
    assert any(line.startswith("Gave the central login (codex") for line in said)
    assert (tmp_path / "state" / "sandbox-ai" / "sessions" / "alpha" / "home" / ".codex" / "auth.json").is_file()


def test_a_give_to_a_stopped_run_starts_it_again_with_that_login(tmp_path, monkeypatch):
    kept(tmp_path, "alpha", "codex")
    kept(tmp_path, "beta", "codex", files={})
    with pytest.raises(ValueError, match="does not run"):
        sl.cli_give(["beta", "--from-session", "alpha", "--yes"], out=lambda line: None)
    ran = []
    asked = on_terminal(monkeypatch, [""], ran)
    assert sl.cli_give(["beta", "--from-session", "alpha", "--yes"], out=lambda line: None) == 0
    assert ran == [["sandbox-ai", "resume", "beta", "--auth-from-session", "alpha"]] and "with that login" in asked[0]


def test_an_import_over_a_login_of_another_account_replaces_it_after_a_no_first_question(tmp_path, monkeypatch):
    kept(tmp_path, "alpha", "claude")
    kept(tmp_path, "other", "claude", files=claude_files(account="acc-2", refresh="9"))
    assert sl.cli_import(args(yes=True)) == 0
    with pytest.raises(ValueError, match="another account.*--replace"):
        sl.cli_import(args(from_session="other"), ask=lambda question: False)
    asked = []
    assert sl.cli_import(args(from_session="other"), ask=lambda question: asked.append(question) or True) == 0
    assert asked[0].startswith("the central claude login is of another account") and asked[0].endswith(
        "replace it with this one?")
    assert len(asked) == 1, "the yes to the replacement is the import's yes: not asked twice"
    stored = (central_store(tmp_path, "claude") / ".claude/.credentials.json").read_text()
    assert "refresh-9" in stored
