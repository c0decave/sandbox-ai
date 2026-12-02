"""--decide on the Start page and the Board: a compact field of three drop-downs (Ask / Allow / Deny: Fragen / Erlauben /
Ablehnen) for young packages, new packages and pushes; only what is not "ask" goes into the start's options; a part that
allows in the security mode high or paranoid is a finding on the Board; the labels, tooltips and German words."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402
from sandbox_ai_app import backend, board as B, i18n, labels, widgets  # noqa: E402
from sandbox_ai_app import decide_field as DF  # noqa: E402

needs_launcher = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                    reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_the_field_speaks_in_values_and_shows_words(qapp):
    field = DF.DecideField()
    try:
        assert field.value() == []
        assert [box.accessibleName() for box in field.boxes.values()] == ["Young packages", "New packages", "Pushes"]
        assert [field.boxes["pushes"].itemText(i) for i in range(3)] == ["Ask", "Allow", "Deny"]
        changed = []
        field.changed.connect(lambda: changed.append(1))
        field.boxes["pushes"].setCurrentIndex(2)
        field.boxes["young-packages"].setCurrentIndex(1)
        assert field.value() == ["young-packages=allow", "pushes=deny"] and len(changed) == 2
        field.set_value(["new-packages=allow", "pushes=ask", "nonsense", "young-packages=maybe", "pushes=deny"])
        assert field.value() == ["new-packages=allow", "pushes=deny"]
        field.set_value(None)
        assert field.value() == []
        assert "malicious package is never covered" in field.boxes["pushes"].toolTip()
        tip = field.boxes["pushes"].itemData(1, QtCore.Qt.ItemDataRole.ToolTipRole)
        assert "without a question" in tip and "each one is recorded" in tip
    finally:
        field.deleteLater()


def test_the_words_in_german(qapp):
    i18n.set_language("de")
    try:
        field = DF.DecideField()
        assert [field.boxes["pushes"].itemText(i) for i in range(3)] == ["Fragen", "Erlauben", "Ablehnen"]
        assert [box.accessibleName() for box in field.boxes.values()] == ["Junge Pakete", "Neue Pakete", "Pushes"]
        field.deleteLater()
        assert labels.label("--decide") == "Entscheidungen je Art von Frage"
    finally:
        i18n.set_language("en")


@needs_launcher
def test_the_start_page_has_the_field(qapp):
    from sandbox_ai_app import ui
    sai = backend.SandboxAI()
    form = ui.OptionsForm(sai.options())
    try:
        field = form.widgets["--decide"]
        assert isinstance(field, DF.DecideField) and form.values()["--decide"] == []
        assert "--decide" not in backend.argv_from_values(sai.options(), form.values())
        field.boxes["young-packages"].setCurrentIndex(1)
        field.boxes["pushes"].setCurrentIndex(2)
        assert form.values()["--decide"] == ["young-packages=allow", "pushes=deny"]
        argv = backend.argv_from_values(sai.options(), form.values())
        assert argv.count("--decide") == 2 and "young-packages=allow" in argv and "pushes=deny" in argv
        form.set_values({"--decide": ["new-packages=deny"]})
        assert field.value() == ["new-packages=deny"]
    finally:
        form.deleteLater()


@needs_launcher
def test_the_board_shows_it_in_the_approvals_part_and_warns_in_a_strict_mode(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    from sandbox_ai_app.board_view import BoardPage
    page = BoardPage(backend.SandboxAI(), lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.add_node("approvals")
        node = page.board.first("approvals")
        page.inspect(node)
        field = next(c for c in page.inspector_holder.findChildren(DF.DecideField))
        field.boxes["pushes"].setCurrentIndex(1)
        assert page.board.first("approvals").props["--decide"] == ["pushes=allow"]
        assert "--decide pushes=allow" in page.preview.toPlainText()
        sai = backend.SandboxAI()
        board = B.from_argv(sai, "claude", ["--decide", "pushes=allow", "--decide", "young-packages=deny"])
        assert board.first("approvals").props["--decide"] == ["pushes=allow", "young-packages=deny"]
        warned = [p for p in B.problems(sai, B.from_argv(sai, "claude", ["--mode", "high", "--decide", "pushes=allow"]))
                  if "--decide pushes=allow" in p.text]
        assert warned and warned[0].level == "warning" and "security mode high" in warned[0].text
        assert not [p for p in B.problems(sai, B.from_argv(sai, "claude", ["--mode", "high", "--decide", "pushes=deny"]))
                    if "--decide" in p.text]
        assert not [p for p in B.problems(sai, board) if "--decide" in p.text]
    finally:
        page.deleteLater()


def test_words_the_launcher_reads_are_shown_as_it_reads_them_and_the_others_are_said(qapp):
    """The launcher lowercases and strips a word (Pushes = Deny is pushes=deny): the field shows that, not Ask; a word
    it cannot read (the launcher refuses the start with it) is named below the drop-downs, not shown as Ask."""
    field = DF.DecideField()
    try:
        field.set_value(["Young-Packages=Allow", " pushes = deny ", "pushes=maybe", "nonsense"])
        assert field.value() == ["young-packages=allow", "pushes=deny"]
        assert not field.note.isHidden() or field.isHidden()  # (a hidden parent: judged by its own flag)
        assert "pushes=maybe" in field.note.text() and "nonsense" in field.note.text()
        field.set_value(["pushes=allow"])
        assert field.note.text() == "" and field.note.isHidden()
    finally:
        field.deleteLater()


@needs_launcher
def test_the_board_names_a_decide_word_it_cannot_show(qapp):
    sai = backend.SandboxAI()
    board = B.from_argv(sai, "claude", ["--decide", "Pushes=Allow"])
    assert board.first("approvals").props["--decide"] == ["Pushes=Allow"]
    assert B.problems(sai, B.from_argv(sai, "claude", ["--mode", "high", "--decide", "Pushes=Allow"])) and \
        [p for p in B.problems(sai, B.from_argv(sai, "claude", ["--mode", "high", "--decide", "Pushes=Allow"]))
         if "pushes=allow" in p.text.lower()]
