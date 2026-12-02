"""Review round 1 (2026-11-30) of the Credentials page: what it showed or hid that the command line knows.

  A variable given with Give to a running sandbox… (secrets give --env) was nowhere in Given to sandboxes: it could be
  given from the page but taken back only with a command typed in a terminal."""
import json
import re

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import credentials_page as C  # noqa: E402
from test_credentials_edit_give_app import SHOWN, Sai, dialog_of, loaded, said, world  # noqa: E402,F401 - the fixtures
from test_board_live_parts import live, sandboxes  # noqa: E402,F401 - the fixtures of the Board with a run
from test_board_devices import board, no_cache  # noqa: E402,F401
from test_remote_parity import asked, cleaned, env, sai, synchronous  # noqa: E402,F401


VARIABLES = {"run": "codex-1a2b3c4d", "name": "api", "variables": [
    {"name": "GH_TOKEN", "secret": "GH_PUSH", "since": 1, "revoked": False},
    {"name": "OLD_ONE", "secret": "OLD_ONE", "since": 1, "revoked": True}]}


def with_variables(world):
    world.sai.answers[("net", "show")] = lambda args: (0, json.dumps(SHOWN if args[2] == "codex-1a2b3c4d" else {}), "")
    world.sai.answers[("secrets", "list")] = lambda args: (0, json.dumps(VARIABLES if args[3] == "codex-1a2b3c4d"
                                                                          else {"variables": []}), "")


def test_a_variable_given_while_the_sandbox_runs_is_listed_and_taken_back_with_secrets_revoke(world, wait):
    with_variables(world)
    page = loaded(world, wait)
    page.show_given("local", "codex-1a2b3c4d")
    box = page.given
    assert wait(lambda: box.list.rowCount() == 4, 30), box.message.text()
    rows = [[box.list.item(r, c).text() for c in range(box.list.columnCount())] for r in range(4)]
    assert rows[3] == ["codex-1a2b3c4d (api)", "Variable", "GH_TOKEN", "GH_PUSH", "for new shells (the agent can read it)"]
    assert "OLD_ONE" not in str(rows), "a revoked one is gone from new shells already"
    box.list.clearSelection()
    box.list.selectRow(3)
    box.revoke_button.click()
    assert wait(lambda: any(args[1:3] == ("secrets", "revoke") for args in world.sai.ran), 30), box.message.text()
    assert ("local", "secrets", "revoke", "codex-1a2b3c4d", "GH_TOKEN") in world.sai.ran
    assert not any(args[1:3] == ("net", "revoke") for args in world.sai.ran), "a variable is no proxy key"
    question = next(text for action, text in world.asked if action == "net-revoke")
    assert "Variable GH_TOKEN" in question and "keeps it" in question
    said(wait, box.message, "Taken back from 1 of 1 sandboxes.")


def test_keys_and_variables_selected_together_are_taken_back_each_its_way(world, wait):
    with_variables(world)
    page = loaded(world, wait)
    page.show_given("local", "codex-1a2b3c4d")
    box = page.given
    assert wait(lambda: box.list.rowCount() == 4, 30)
    box.list.selectAll()
    box.revoke_button.click()
    assert wait(lambda: any(args[1:3] == ("secrets", "revoke") for args in world.sai.ran), 30)
    assert wait(lambda: any(args[1:3] == ("net", "revoke") for args in world.sai.ran), 30)
    said(wait, box.message, "Taken back from 1 of 1 sandboxes.")


def test_a_vpn_profile_that_could_not_be_removed_says_why(qapp, monkeypatch, wait):
    """Remove… on one profile read the list again and said nothing of a refusal: the profile was still there, with no
    word why (several at once reported each failure)."""
    from sandbox_ai_app import vpn_page, widgets
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = Sai()
    sai.vpn_remove = lambda name: (1, "", "sandbox-ai vpn: home is used by the start api (sandbox-ai vpn show home)\n")
    box = vpn_page.VpnBox(sai)
    box.refresh()
    assert wait(lambda: box.profiles.rowCount() == 1, 30)
    box.profiles.selectRow(0)
    box.remove()
    said(wait, box.message, "is used by the start api")
    assert box.message.text().startswith("Not removed")
    box.deleteLater()


def test_a_removed_identity_is_not_said_to_be_saved(qapp, monkeypatch, wait):
    """Remove… of one identity ended in the message of a save: "work saved."."""
    from sandbox_ai_app import identities_page, widgets
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(identities_page, "ask_first", lambda *a, **k: True)
    sai = Sai()
    sai.identities = lambda: {"work": {"name": "Ada", "email": "", "git": [], "publish": []}}
    sai.call = lambda *args, timeout=60, input=None: (0, "work removed\n", "")
    box = identities_page.IdentitiesBox(sai)
    box.refresh()
    assert wait(lambda: box.list.rowCount() == 1, 30)
    box.list.selectRow(0)
    box.remove()
    said(wait, box.message, "removed")
    assert "saved" not in box.message.text()
    box.deleteLater()


@pytest.mark.parametrize("how", ["key", "variable", "login"])
def test_the_given_tab_shows_what_was_just_given(world, wait, monkeypatch, how):
    """Give to a running sandbox… left Given to sandboxes as it was (its list and the count in its tab's title):
    what had just been given was there only after a Refresh."""
    page = loaded(world, wait)
    world.sai.answers[("net", "show")] = lambda args: (0, json.dumps({"git": [], "api_keys": []}), "")
    page.show_given("local", None)
    assert wait(lambda: not widgets_busy(page.given), 30)
    assert page.given.list.rowCount() == 0
    world.sai.answers[("net", "show")] = lambda args: (0, json.dumps(SHOWN if args[2] == "codex-1a2b3c4d" else {}), "")

    def fill(dialog):
        dialog.host.setText("api.example.com" if how == "key" else "git.example.org")
        if how == "variable":
            dialog.as_env.setChecked(True)
        if how == "login":
            dialog.as_login.setChecked(True)
    if how == "login":
        page.git.list.selectRow(0)
        dialog_of(monkeypatch, C.GiveDialog, lambda dialog: None)
        page.git.give_button.click()
    else:
        page.secrets.selectRow(0)
        dialog_of(monkeypatch, C.GiveDialog, fill)
        page.give_key_button.click()
    assert wait(lambda: page.given.list.rowCount() == 3, 30), (page.given.list.rowCount(), page.message.text())
    assert page.tabs.tabText(page.tab_of("given")) == "Given to sandboxes (3)"


def widgets_busy(box):
    from sandbox_ai_app import widgets
    return widgets.busy(box)


def test_a_value_that_cannot_be_kept_is_said_before_anything_is_sent(world, wait, monkeypatch):
    """Add on the Secrets tab sent a value with a tab in it (or past the limit) and said "Not kept: invalid name or
    value" - which of the two, and what is allowed, was not said. Now the value is checked first."""
    from sandbox_ai_app import backend, widgets
    page = loaded(world, wait)
    real = backend.SandboxAI.valid_secret
    world.sai.secret_name, world.sai.secret_limit = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}"), 8192
    monkeypatch.setattr(world.sai, "valid_secret", lambda name, value=None: real(world.sai, name, value), raising=False)
    page.name.setText("API_TOKEN")
    page.value.setText("abc\tdef")
    monkeypatch.setattr(widgets, "SHOWN", [])
    page.set_secret()
    assert widgets.SHOWN and "one line" in widgets.SHOWN[-1][1] and "8192" in widgets.SHOWN[-1][1]
    assert not any(args[1:3] == ("secrets", "set") for args in world.sai.ran)
    assert page.value.text() == "abc\tdef", "what was typed stays to be corrected"


def test_a_give_the_board_could_not_make_is_not_shown_as_done(live, sai):
    """Add now of a key or a variable on the Board: what the command refused went into the board's notice as "ok" (the
    success style, logged as information) - a refusal is a warning."""
    from test_board_live_parts import button, look, parts
    from test_remote_parity import answer
    board = live["board"]
    answer(sai, ["secrets", "give", "wild-dromouse", "OPENAI", "--api-key", "api.openai.com", "--as", "OPENAI"], "",
           status=1, err="sandbox-ai secrets: no secret OPENAI\n")
    board.board.first("agent").props["--api-key"] = ["api.openai.com=OPENAI"]
    look(board, "agent", parts())
    button(board, "Add now: --api-key api.openai.com=OPENAI").click()
    assert "no secret OPENAI" in board.notice.text()
    assert board.notice.property("role") == "notice-warn"
    answer(sai, ["secrets", "revoke", "wild-dromouse", "OPENAI_API_KEY"], "", status=1,
           err="sandbox-ai secrets: no variable OPENAI_API_KEY was given\n")
    board.board.first("agent").props["--secret-env"] = []
    look(board, "agent", parts(added=[["--secret-env", "OPENAI_API_KEY=OPENAI"]]))
    button(board, "Remove now: --secret-env OPENAI_API_KEY=OPENAI").click()
    assert "no variable OPENAI_API_KEY" in board.notice.text() and board.notice.property("role") == "notice-warn"
