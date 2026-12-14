"""New from this sandbox ▸ (a session's right click on the Sessions page and on a terminal tab): a new sandbox with the
session's settings (with its workspaces or without), a new project on the Board seeded with its start, a preset of
yours made from it. Offscreen against stand-ins that record what sandbox-ai was asked (nothing is started or kept)."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402

from test_accessibility import unnamed  # noqa: E402
from test_session_state_app import sai, ui  # noqa: E402,F401
from test_session_transfer import at_once, page_on, session  # noqa: E402
from test_terminal_reopen import stub_web, terminal  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

PLAN = {"from": "web", "agent": "codex", "name": "web-2", "options": ["--workspace", "/srv/w,/srv/lib", "--mount",
                                                                         "/srv/data:/mnt/data:ro", "--backend",
                                                                         "podman"],
        "agent_args": [], "command": [], "line": "sandbox-ai codex --session web-2", "workspaces": ["/srv/w", "/srv/lib"],
        "with_workspaces": True, "dropped": ["--pod-name"], "problems": [], "paths": [], "started": False}
FREE = {**PLAN, "options": ["--mount", "/srv/data:/mnt/data:ro", "--backend", "podman"], "workspaces": [],
        "with_workspaces": False}


@pytest.fixture(autouse=True)
def at_once_here(monkeypatch):
    from sandbox_ai_app import session_new_dialogs
    monkeypatch.setattr(session_new_dialogs, "background", at_once)


def answer(sai, plan):
    sai.answer = (0, json.dumps(plan), "")


def entries(group):
    return {e[0]: e for e in group.entries if e is not None}


# -- the words of the command --

def test_the_words_of_session_new_from(sai):
    answer(sai, PLAN)
    assert sai.session_new_from("web")["name"] == "web-2"
    assert sai.calls[-1] == ("session", "new-from", "web", "--json")
    sai.session_new_from("web", new_name="x-1", without_workspaces=True, start=True)
    assert sai.calls[-1] == ("session", "new-from", "web", "--json", "--name", "x-1", "--without-workspaces", "--start")
    sai.session_new_from("web", workspaces=["/srv/a", "/srv/b"])
    assert sai.calls[-1] == ("session", "new-from", "web", "--json", "--workspace", "/srv/a", "--workspace", "/srv/b")
    for bad in (dict(name="-x"), dict(name="web", new_name="../x"), dict(name="web", workspaces=["rel"]),
                dict(name="web", workspaces=["/a"], without_workspaces=True)):
        with pytest.raises(ValueError):
            sai.session_new_from(**bad)


def test_a_plan_with_problems_is_returned_and_a_failure_says_its_words(sai):
    answer(sai, {**PLAN, "problems": ["its VPN is lent by another run"]})
    assert sai.session_new_from("web")["problems"] == ["its VPN is lent by another run"]
    sai.answer = (1, "", "sandbox-ai session: No session named web\n")
    with pytest.raises(ValueError, match="No session named web"):
        sai.session_new_from("web")


# -- the submenu --

def test_the_submenu_offers_four_ways_and_says_why_not(ui, sai, monkeypatch):
    from sandbox_ai_app import session_new_dialogs as SND
    monkeypatch.setattr(sai, "session_new_supported", lambda host="local": host != "old")
    group = SND.group(page_on(ui, sai, monkeypatch, session()), session())
    assert group.title == "New from this sandbox"
    found = entries(group)
    assert list(found) == ["New sandbox with these settings (with its workspaces)…",
                           "New sandbox with these settings (without workspaces)…",
                           "New project on the Board from this sandbox…", "Save as preset…"]
    assert all(e[1] and e[2] is None for e in found.values())
    for instance, why in ((None, "Select one session first."),
                          (backend.Instance("run", "run:x", "x", state="running"), "Only a session keeps"),
                          (session(host="old"), "older")):
        group = SND.group(page_on(ui, sai, monkeypatch, instance), instance)
        assert all(not e[1] and why in e[2] for e in entries(group).values()), (why, entries(group))


def test_the_sessions_right_click_lists_the_submenu(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_new_supported", lambda host="local": True)
    page = page_on(ui, sai, monkeypatch, session())
    monkeypatch.setattr(page, "several", lambda: False)
    titles = [getattr(e, "title", None) for e in page.table_menu_entries()]
    assert "New from this sandbox" in titles and titles.index("New from this sandbox") == \
        titles.index("Copy, move, export") + 1


# -- the dialog --

def test_the_dialog_shows_the_command_line_and_starts_it_with_the_name(ui, sai, monkeypatch):
    from sandbox_ai_app import session_new_dialogs as SND
    monkeypatch.setattr(sai, "session_new_supported", lambda host="local": True)
    made = []
    answer(sai, PLAN)
    dialog = SND.NewFromDialog(None, sai, session(), True, succeeded=lambda: made.append(1))
    assert sai.calls[-1] == ("session", "new-from", "web", "--json"), "the plan: nothing is made by reading it"
    assert unnamed(dialog) == [] and dialog.new_name.text() == "web-2" and dialog.start_button.isEnabled()
    line = dialog.line.toPlainText()
    assert line.startswith("sandbox-ai codex --session web-2 --no-config --workspace /srv/w,/srv/lib --mount ")
    assert "--pod-name" in dialog.output.toPlainText(), "what was left out is said"
    dialog.new_name.setText("trial")
    assert dialog.line.toPlainText().startswith("sandbox-ai codex --session trial --no-config")
    dialog.new_name.setText("../bad")
    assert not dialog.start_button.isEnabled()
    dialog.new_name.setText("trial")
    answer(sai, {**PLAN, "name": "trial", "started": True})
    dialog.start_button.click()
    assert sai.calls[-1] == ("session", "new-from", "web", "--json", "--name", "trial", "--start")
    assert made == [1] and "Started: trial" in dialog.status.text() and not dialog.start_button.isEnabled()


def test_without_workspaces_a_folder_is_chosen_first(ui, sai, monkeypatch):
    from sandbox_ai_app import session_new_dialogs as SND
    answer(sai, FREE)
    dialog = SND.NewFromDialog(None, sai, session(), False)
    assert sai.calls[-1] == ("session", "new-from", "web", "--json", "--without-workspaces")
    assert unnamed(dialog) == [] and not dialog.start_button.isEnabled()
    assert "Choose the folder" in dialog.start_button.toolTip()
    assert "--workspace" not in dialog.line.toPlainText()
    dialog.folder.set_value("/srv/other")
    assert dialog.start_button.isEnabled()
    assert "made first" in dialog.folder_status.text(), "a folder that is not there is made, not refused"
    assert dialog.line.toPlainText().startswith("sandbox-ai codex --session web-2 --no-config --workspace /srv/other "
                                                "--mount")
    answer(sai, {**FREE, "started": True, "workspaces": ["/srv/other"]})
    dialog.start_button.click()
    assert sai.calls[-1] == ("session", "new-from", "web", "--json", "--name", "web-2", "--workspace", "/srv/other",
                             "--start")


def test_a_plan_with_problems_cannot_be_started_and_a_failure_is_shown(ui, sai, monkeypatch):
    from sandbox_ai_app import session_new_dialogs as SND
    answer(sai, {**PLAN, "problems": ["its VPN is lent by another run (--vpn-lent-by)"]})
    dialog = SND.NewFromDialog(None, sai, session(), True)
    assert not dialog.start_button.isEnabled() and "lent by another run" in dialog.output.toPlainText()
    sai.answer = (1, "", "sandbox-ai session: No session named web\n")
    dialog = SND.NewFromDialog(None, sai, session(), True)
    assert "No session named web" in dialog.output.toPlainText() and not dialog.start_button.isEnabled()
    answer(sai, PLAN)
    dialog = SND.NewFromDialog(None, sai, session(), True)
    sai.answer = (1, "", "the new sandbox did not start (exit status 3)\n  no image")
    dialog.start_button.click()
    assert "no image" in dialog.output.toPlainText() and "Not started" in dialog.status.text()
    assert dialog.start_button.isEnabled(), "again, once the cause is gone"


def test_a_session_of_a_host_is_read_and_started_there(ui, sai, monkeypatch):
    from sandbox_ai_app import session_new_dialogs as SND
    ran = []

    def host_run(host, *args, timeout=120, **kw):
        ran.append((host, args))
        return 0, json.dumps(PLAN), ""
    monkeypatch.setattr(sai, "host_run", host_run)
    dialog = SND.NewFromDialog(None, sai, session(host="ct1"), True)
    assert ran == [("ct1", ("session", "new-from", "web", "--json"))]
    assert dialog.line.toPlainText().startswith("On ct1: sandbox-ai codex --session web-2")
    dialog.start_button.click()
    assert ran[-1][0] == "ct1" and ran[-1][1][-1] == "--start"


# -- the Board and the preset --

def test_new_project_on_the_board_asks_with_or_without_workspaces(ui, sai, monkeypatch):
    from sandbox_ai_app import session_new_dialogs as SND
    monkeypatch.setattr(sai, "session_new_supported", lambda host="local": True)
    page = page_on(ui, sai, monkeypatch, session())
    got = []
    page.new_board_request = lambda *args: got.append(args) or True
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", False)
    answer(sai, FREE)
    assert SND.to_board(page, session()) is False
    assert sai.calls[-1] == ("session", "new-from", "web", "--json", "--without-workspaces")
    assert got == [("local", "codex", FREE["options"], [], "web")]
    assert "workspaces" in " ".join(text for _title, text, _d in widgets.SHOWN) or widgets.SHOWN
    monkeypatch.setattr(widgets, "AUTO_CHOICE", True)
    answer(sai, PLAN)
    assert SND.to_board(page, session()) is True
    assert sai.calls[-1] == ("session", "new-from", "web", "--json") and got[-1][2] == PLAN["options"]
    got.clear()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # cancelled: nothing is read
    calls = len(sai.calls)
    assert SND.to_board(page, session()) is None and len(sai.calls) == calls and got == []


def test_the_board_takes_the_start_as_a_new_board_not_applied(qapp, sai, monkeypatch):
    from sandbox_ai_app.board_view import BoardPage
    page = BoardPage(sai, lambda *a, **k: None, lambda: {"board_grid": 20})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    try:
        assert page.new_from_start("local", "codex", list(PLAN["options"]), [], "web") is True
        assert page.directory is None and page.dirty(), "no project folder; not applied (kept as a draft)"
        assert [n.props.get("path") for n in page.board.of_kind("workspace")] == ["/srv/w", "/srv/lib"]
        assert [n.props.get("source") for n in page.board.of_kind("mount")] == ["/srv/data"]
        assert page.new_from_start("ct9", "codex", [], [], "web") is False, "a host the Board does not start on"
    finally:
        page.close()
        page.deleteLater()


def test_save_as_preset_has_a_tick_for_the_workspaces(qapp, sai, monkeypatch):
    from sandbox_ai_app import board as B, presets as PR
    from sandbox_ai_app.preset_gallery import SavePresetDialog, save_board_preset
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    board = B.from_argv(sai, "codex", list(PLAN["options"]), [])
    dialog = SavePresetDialog(None, sai, None, session=("web", "codex", True))
    assert unnamed(dialog) == [] and dialog.name.text() == "web" and "codex" in dialog.description.toPlainText()
    assert dialog.choices()["workspaces"] is True and dialog.workspaces.isEnabled()
    plain = SavePresetDialog(None, sai, None)
    assert plain.choices()["workspaces"] is None, "a board's own dialog: as it was"
    choices = {**dialog.choices(), "title": "With them"}
    kept = save_board_preset(None, sai, board, choices, host="local")
    assert any("workspace" in str(o) for o in kept.options) and any(p.default == "/srv/w" for p in kept.placeholders)
    choices = {**dialog.choices(), "title": "Without them", "workspaces": False}
    free = save_board_preset(None, sai, board, choices, host="local")
    assert "--workspace" not in free.options and not [p for p in free.placeholders if p.default == "/srv/w"]
    assert [p.default for p in free.placeholders if "mount" in p.marker] == ["/srv/data"], "the other folders stay"
    assert {p.id for p in PR.load_mine(sai)[0]} >= {kept.id, free.id}


def test_the_preset_entry_saves_the_session_as_a_preset_of_yours(ui, sai, monkeypatch):
    from sandbox_ai_app import presets as PR, preset_gallery, session_new_dialogs as SND
    monkeypatch.setattr(sai, "session_new_supported", lambda host="local": True)
    page = page_on(ui, sai, monkeypatch, session())
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(preset_gallery.SavePresetDialog, "exec", lambda self: QtWidgets.QDialog.DialogCode.Accepted)
    answer(sai, PLAN)
    SND.to_preset(page, session())
    mine = PR.load_mine(sai)[0]
    assert [p.title for p in mine] == ["web"] and any(p.default == "/srv/w" for p in mine[0].placeholders)


def test_a_terminal_tab_has_the_submenu_when_the_window_builds_it(ui, sai, terminal, stub_web, monkeypatch):
    monkeypatch.setattr(sai, "session_new_supported", lambda host="local": True)
    sessions = page_on(ui, sai, monkeypatch, session())
    page = terminal.TerminalsPage(stub_web, sai=sai)
    try:
        entry = page.new_from_entry(session())
        assert entry == ("New from this sandbox", False, "Not a session the app knows (yet): see Sessions", None)
        page.new_from_menu_request = lambda instance: sessions.new_from_group(instance)
        group = page.new_from_entry(session())
        assert group.title == "New from this sandbox" and len(entries(group)) == 4
        assert page.new_from_entry(None)[1] is False
    finally:
        page.close_all()
        page.deleteLater()


def test_with_workspaces_the_note_says_the_folders_and_the_project_file_are_shared(ui, sai, monkeypatch):
    from sandbox_ai_app import session_new_dialogs as SND
    answer(sai, PLAN)
    dialog = SND.NewFromDialog(None, sai, session(), True)
    assert "same folders" in dialog.folder_note.text() and ".sandbox-ai.json" in dialog.folder_note.text()
