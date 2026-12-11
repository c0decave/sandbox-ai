"""Board review (is a setup SHOWN as it starts): a value given equal to the launcher's default is not "unset" where a
security mode has another default (modes.py: lax asks nothing, high and paranoid check every push) - the board keeps
and writes it, and an unset choice shows what the mode makes of it."""
import os

import pytest

from sandbox_ai_app import backend, board as B

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def sai():
    return backend.SandboxAI()


def added_by_mode(sai, mode, argv):
    modes = sai.launcher.load_modes()
    return modes.defaults(mode, modes.explicit(sai.launcher, ["claude", *argv]))


CASES = [("lax", ["--ask", "on"]), ("high", ["--privacy-check", "public"]),
         ("paranoid", ["--ask", "on", "--privacy-check", "public"]), ("lax", ["--ask=off"]),
         ("high", ["--privacy-check", "always"])]


@pytest.mark.parametrize("mode, options", CASES)
def test_a_value_equal_to_the_launchers_default_still_beats_the_modes_default(sai, mode, options):
    argv = ["--mode", mode, *options]
    board = B.from_argv(sai, "claude", argv)
    out = B.launcher_argv(sai, board, local=False)
    assert added_by_mode(sai, mode, out) == added_by_mode(sai, mode, argv), out


@pytest.mark.parametrize("mode, options", CASES)
def test_the_project_file_of_a_board_holds_the_value_as_well(sai, mode, options):
    board = B.from_argv(sai, "claude", options)
    document, _ = B.project_document(sai, board)
    modes = sai.launcher.load_modes()
    given = modes.explicit(sai.launcher, ["claude", *sai.launcher.canonical_options(document["options"])])
    assert given == modes.explicit(sai.launcher, ["claude", *options])


def test_a_choice_no_part_owns_given_as_its_default_is_kept_in_other_options(sai):
    board = B.from_argv(sai, "claude", ["--git-logins", "on"])
    assert board.extra == ["--git-logins", "on"]
    assert "--git-logins" in B.launcher_argv(sai, board, local=False)


def test_an_unset_choice_shows_what_the_security_mode_makes_of_it(sai):
    board = B.from_argv(sai, "claude", ["--mode", "lax"])
    assert B.choice_default(sai, board, "--ask") == "off"
    assert B.choice_default(sai, board, "--privacy-check") == "public"
    board = B.from_argv(sai, "claude", ["--mode=high"])
    assert B.choice_default(sai, board, "--privacy-check") == "always"
    assert B.choice_default(sai, board, "--ask") == "on"
    board = B.from_argv(sai, "claude", [])
    board.document_extra = {"mode": "lax"}
    assert B.choice_default(sai, board, "--ask") == "off"
    assert B.choice_default(sai, B.from_argv(sai, "claude", []), "--ask") == "on"


def test_a_modes_floor_and_the_launchers_plan_decide_what_an_unset_choice_is(sai):
    floor = B.from_argv(sai, "claude", ["--mode-at-least", "high"])  # (a preset's: at least high, the launcher's own)
    assert B.choice_default(sai, floor, "--privacy-check") == "always"
    assert B.choice_default(sai, B.from_argv(sai, "claude", ["--mode-at-least", "low"]), "--privacy-check") == "public"
    stricter = B.from_argv(sai, "claude", ["--mode", "paranoid", "--mode-at-least", "high"])
    assert B.board_mode(stricter) == "paranoid"
    assert B.board_mode(B.from_argv(sai, "claude", ["--mode", "lax", "--mode-at-least", "high"])) == "high"
    plan = {"mode": {"name": "lax"}}  # (the dry run knows the mode the start really gets)
    assert B.choice_default(sai, B.from_argv(sai, "claude", []), "--ask", plan) == "off"


def test_the_approvals_part_shows_the_modes_default_and_keeps_a_value_chosen_against_it(qapp, tmp_path, monkeypatch, wait):
    from test_board_review2 import end_page, isolated, make_page, settled
    isolated(tmp_path, monkeypatch)
    sai = backend.SandboxAI()
    page = make_page(sai, qapp)
    try:
        board = B.from_argv(sai, "claude", ["--mode", "lax"])
        page.load(board, "")
        page.activateWindow()
        page.add_node("approvals")
        node = page.board.first("approvals")
        page.show_properties(node.id)
        settled(page, wait)
        from sandbox_ai_app import ask_choice
        box = page.findChildren(ask_choice.AskChoice)[-1]
        assert box.currentText() == "off", "lax mode: no questions - the part says so, not 'on'"
        box.setCurrentText("on")  # (the human wants the questions back, against the mode)
        settled(page, wait)
        assert page.board.first("approvals").props.get("--ask") == "on"
        out = B.launcher_argv(sai, page.board, local=False)
        assert "--ask" in out and out[out.index("--ask") + 1] == "on", out
    finally:
        end_page(page)
