"""User 2026-12-09: "Presets müssen IMMER out of the box laufen" - android-debugging on the Board started with
`--mount <folder:apks>:/mnt/apks:ro` (its placeholders, never filled) and every check read them as folders that are
not there. A value of a preset that has a default is filled in with it when its board is made; only one without a
default is left to fill in."""
import pytest

pytest.importorskip("PySide6.QtWidgets")
from sandbox_ai_app import board as B  # noqa: E402
from sandbox_ai_app import presets as PR  # noqa: E402
from test_board_review2 import page  # noqa: E402,F401


def sandbox_preset(page, ident):
    return next(p for p in PR.catalogue(page.sai, "local").presets if p.name == ident and p.source == "sandbox-ai")


def test_a_preset_with_defaults_makes_a_board_with_nothing_left_to_fill_in(page):
    preset = sandbox_preset(page, "android-debugging")
    board = PR.build(page.sai, preset, None, agent="claude")
    left = [marker for marker, _ in B.placeholders(board)]
    assert not [m for m in left if m.startswith("<folder:")], left
    text = " ".join(B.argv_of(board) if hasattr(B, "argv_of") else map(str, [n.props for n in board.nodes]))
    assert "~/sandbox-ai/android-debugging/apks" in text and "<folder:apks>" not in text


def test_a_value_the_human_gave_wins_over_the_default(page):
    preset = sandbox_preset(page, "android-debugging")
    marker = next(p.marker for p in preset.placeholders if p.marker.startswith("<folder:apks"))
    board = PR.build(page.sai, preset, None, agent="claude", values={marker: "/data/apks"})
    text = " ".join(map(str, [n.props for n in board.nodes]))
    assert "/data/apks" in text and "~/sandbox-ai/android-debugging/apks" not in text
