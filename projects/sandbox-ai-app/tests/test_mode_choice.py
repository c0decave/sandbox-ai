"""The security mode's choosers show each mode by its label (0.2.90, the user 2026-12-28): the mode open is "Everything
allowed" / "Alles erlaubt" in the Board's and the options' drop-downs, the team members' mode choosers too; the value
stays the launcher's own (open), as --ask's words do (ask_choice.ValueChoice)."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import ask_choice as AC, backend, i18n, security_mode as SM, widgets  # noqa: E402

needs_launcher = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                    reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
MODES = ["", "open", "lax", "low", "medium", "high", "paranoid"]


def shown(box):
    return [box.model().item(i).text() for i in range(box.count())]


def test_the_mode_choice_speaks_in_values_and_shows_labels(qapp):
    box = SM.ModeChoice(MODES, "medium")
    assert isinstance(box, AC.ValueChoice) and box.currentText() == "medium"
    assert [box.itemText(i) for i in range(box.count())] == MODES
    assert shown(box) == ["", "Everything allowed", "lax", "low", "medium", "high", "paranoid"]
    assert "telemetry stays off" in box.itemData(1, AC.Qt.ItemDataRole.ToolTipRole)
    assert "provider only" in box.itemData(4, AC.Qt.ItemDataRole.ToolTipRole)
    box.setCurrentText("open")
    assert box.currentText() == "open" and box.findText("open") == 1 and box.findText("Everything allowed") < 0
    i18n.set_language("de")
    try:
        assert shown(SM.ModeChoice(MODES))[1] == "Alles erlaubt"
    finally:
        i18n.set_language("en")


def test_ask_choice_is_one_of_them(qapp):
    box = AC.AskChoice(["on", "off", "allow"], "on")
    assert isinstance(box, AC.ValueChoice) and shown(box)[2] == "⚠ Always allow everything"


@needs_launcher
def test_the_start_options_show_everything_allowed_and_give_open(qapp):
    from sandbox_ai_app import ui
    sai = backend.SandboxAI()
    form = ui.OptionsForm(sai.options())
    try:
        for option in ("--mode", "--mode-at-least"):
            box = form.widgets[option]
            assert isinstance(box, SM.ModeChoice), option
            assert "Everything allowed" in shown(box) and "open" not in shown(box)
        box = form.widgets["--mode"]
        box.setCurrentIndex(shown(box).index("Everything allowed"))
        assert form.values()["--mode"] == "open"
        argv = backend.argv_from_values(sai.options(), form.values())
        assert argv[argv.index("--mode") + 1] == "open"
        form.set_values({"--mode": "lax"})
        assert box.currentText() == "lax" and box.model().item(box.currentIndex()).text() == "lax"
    finally:
        form.deleteLater()


def test_a_team_members_mode_chooser_shows_everything_allowed_and_gives_open(qapp):
    """The Teams page's Start a team... (and the Board's Team part, the same rows): each member's mode by its label."""
    from sandbox_ai_app import team_page
    dialog = team_page.StartDialog(None, "local", False, "/srv/w", [], modes=MODES[1:])
    try:
        dialog.name.setText("t")
        dialog.members["codex"].setChecked(True)
        dialog.per_member.setChecked(True)
        mode = dialog.member_own["codex"][4]
        assert [mode.itemText(i) for i in range(mode.count())][1:] == [
            "Everything allowed", "lax", "low", "medium", "high", "paranoid"]
        assert "telemetry stays off" in mode.itemData(1, AC.Qt.ItemDataRole.ToolTipRole)
        mode.setCurrentIndex(mode.findData("open"))
        assert dialog.member_settings()[1] == {"codex": {"--mode": "open"}}
    finally:
        dialog.deleteLater()


def test_the_boards_team_part_labels_its_members_modes_too():
    from pathlib import Path  # (a part of board_view.py: read, not imported)
    import sandbox_ai_app
    source = (Path(sandbox_ai_app.__file__).parent / "board_view_02_findings.py").read_text()
    assert "mode.addItem(mode_label(str(choice)), str(choice))" in source
