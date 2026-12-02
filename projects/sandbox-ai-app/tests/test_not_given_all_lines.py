"""A give that failed says the command's whole reason, not its last line (2026-11-30: `secrets give --env` said why on
one line and the restart that gives it on the next; the app showed only "restart with it: ...", never why)."""

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import credentials_page as C  # noqa: E402

ERR = ("sandbox-ai secrets: qtrendr was started by a sandbox-ai that cannot take a variable while it runs: restart "
       "it with it (its conversation continues): sandbox-ai resume qtrendr --restart --secret-env GH\n"
       "sandbox-ai secrets: restart with it: sandbox-ai resume qtrendr --restart --secret-env GH\n")


def test_every_line_of_the_reason_is_said():
    text = C.not_given_text("qtrendr (coding-101)", "", ERR)
    assert text.startswith("Not given to qtrendr (coding-101): ")
    assert "cannot take a variable while it runs" in text and "restart with it" in text


def test_a_long_reason_is_cut_to_its_last_lines():
    err = "".join(f"sandbox-ai x: line {n}\n" for n in range(30))
    text = C.not_given_text("r", "", err)
    assert "line 29" in text and "line 0\n" not in text and text.count("\n") <= C.NOT_GIVEN_LINES


def test_nothing_said_is_said_so():
    assert "the command said nothing" in C.not_given_text("r", "", "  \n")
