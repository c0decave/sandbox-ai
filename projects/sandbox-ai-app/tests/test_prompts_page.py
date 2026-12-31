"""The prompt library in the app (offscreen): the Prompts page (sandbox-ai prompts: list, show, save, copy, delete, export, import,
the preview of what an agent gets, every button's command also on the right-click menu) against the real `sandbox-ai prompts` of the
checkout in SANDBOX_AI_HOME and a temporary configuration folder; the Board's Agent part with its Instructions and First prompt beside
the use case; the page in the navigation; a team member's role that can name a saved prompt."""
import os
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, prompts_page, state, ui, widgets  # noqa: E402

from test_board_todos import form_rows, inspect, window, projects  # noqa: E402,F401
from test_pages_follow_host import isolated, sai, wait_for  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def synchronous(function, *args, done, **kw):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001
        done(None, exc)
        return
    done(result, None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / sub))
        (tmp_path / sub).mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(prompts_page, "background", synchronous)
    return tmp_path


@pytest.fixture
def page(qapp, env):
    page = prompts_page.PromptsPage(backend.SandboxAI())
    yield page
    page.deleteLater()
    qapp.processEvents()


def names(page):
    return [page.list.item(row, 0).text() for row in range(page.list.rowCount())]


def choose(page, name):
    row = next(row for row in range(page.list.rowCount()) if page.list.item(row, 0).text() == name)
    page.list.selectRow(row)
    return page


def library(env):
    return Path(env) / "config" / "sandbox-ai" / "prompts"


def test_the_page_lists_the_templates_and_a_template_is_read_only(qapp, page):
    assert {"Code review", "Security audit", "Pentest assessment", "Refactoring", "Documentation"} <= set(names(page))
    choose(page, "Code review")
    assert page.name.text() == "Code review" and page.kind.currentData() == "instructions"
    assert "Review the code" in page.text.toPlainText()
    assert page.text.isReadOnly() and page.name.isReadOnly() and not page.save_button.isEnabled()
    assert "read-only" in page.save_button.toolTip() and not page.delete_button.isEnabled()
    assert page.duplicate_button.isEnabled() and page.export_button.isEnabled()


def test_new_then_save_keeps_a_prompt_of_your_own_as_a_user_only_file(qapp, page, env):
    page.new()
    assert not page.save_button.isEnabled(), "a name and a text first"
    page.name.setText("House rules")
    page.description.setText("Mine.")
    page.text.setPlainText("Answer in German.")
    page.replace.setChecked(True)
    assert page.save_button.isEnabled()
    page.save()
    assert "Kept: House rules." in page.message.text() and "House rules" in names(page)
    path = library(env) / "house-rules.md"
    assert path.read_text() == ("---\nname: House rules\ndescription: Mine.\nkind: instructions\nreplace: true\n---\n"
                                "Answer in German.\n")
    assert oct(path.stat().st_mode & 0o777) == "0o600" and oct(path.parent.stat().st_mode & 0o777) == "0o700"
    row = next(row for row in range(page.list.rowCount()) if page.list.item(row, 0).text() == "House rules")
    assert page.list.item(row, 2).text() == "yes" and page.list.item(row, 3).text() == "yours"


def test_a_kept_prompt_is_edited_in_place_and_a_task_cannot_replace(qapp, page, env):
    page.new()
    page.name.setText("Go")
    page.kind.setCurrentIndex(page.kind.findData("task"))
    assert not page.replace.isEnabled() and not page.replace.isChecked()
    page.text.setPlainText("Start.")
    page.save()
    choose(page, "Go")
    page.text.setPlainText("Start now.")
    page.save()
    assert (library(env) / "go.md").read_text().endswith("---\nStart now.\n") and names(page).count("Go") == 1
    assert not page.kind.isEnabled(), "the kind of a kept prompt stays"


def test_duplicate_adapts_a_template_under_your_name(qapp, page, env, monkeypatch):
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", staticmethod(lambda *a, **k: ("My review", True)))
    choose(page, "Code review").duplicate()
    assert "My review" in names(page) and (library(env) / "my-review.md").exists()
    choose(page, "My review")
    assert not page.text.isReadOnly() and page.delete_button.isEnabled()
    # (a copy under a name kept already: asked, then replaced - dead-end R24: it ended in "... use --force")
    asked = []
    real = widgets.ask_first
    monkeypatch.setattr(widgets, "ask_first", lambda *a, **k: asked.append(a[1]) or real(*a, **k))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", staticmethod(lambda *a, **k: ("My review", True)))
    choose(page, "Security audit").duplicate()
    assert asked == ["prompt-replace"] and "--force" not in page.message.text()
    assert "Kept as a prompt of your own: My review." in page.message.text()
    assert "vulnerabilit" in (library(env) / "my-review.md").read_text().lower()


def test_save_under_a_name_kept_already_asks_then_replaces_it(qapp, page, env, monkeypatch):
    """Dead-end R24: a new prompt saved under the name of one kept already ended in "... use --force"."""
    page.new()
    page.name.setText("Rules")
    page.text.setPlainText("Old.")
    page.save()
    answers = [False, True]
    monkeypatch.setattr(widgets, "ask_first", lambda *a, **k: a[1] == "prompt-replace" and answers.pop(0))
    page.new()
    page.name.setText("Rules")
    page.text.setPlainText("New.")
    page.save()
    assert "Not replaced" in page.message.text() and (library(env) / "rules.md").read_text().endswith("Old.\n")
    page.save()
    assert "Kept: Rules." in page.message.text() and (library(env) / "rules.md").read_text().endswith("New.\n")


def test_delete_asks_first_removes_one_of_yours_and_never_a_template(qapp, page, env, monkeypatch):
    page.new()
    page.name.setText("Gone")
    page.text.setPlainText("x")
    page.save()
    asked = []
    real = widgets.ask_first
    monkeypatch.setattr(widgets, "ask_first", lambda *a, **k: asked.append(a[1]) or real(*a, **k))
    choose(page, "Gone").delete()
    assert asked == ["prompt-delete"] and "Gone" not in names(page) and not (library(env) / "gone.md").exists()
    choose(page, "Security audit")
    page.delete()
    assert asked == ["prompt-delete"] and "Security audit" in names(page)


def test_export_and_import_round_trip_a_md_file(qapp, page, env, monkeypatch, tmp_path):
    target = tmp_path / "out.md"
    monkeypatch.setattr(state, "choose_save", lambda *a, **k: str(target))
    choose(page, "Refactoring").export()
    assert target.read_text().startswith("---\nname: Refactoring\n") and "Written" in page.message.text()
    monkeypatch.setattr(state, "choose_file", lambda *a, **k: str(target))
    target.write_text(target.read_text().replace("name: Refactoring", "name: Refactoring mine"))
    page.import_()
    assert "Refactoring mine" in names(page) and "Imported" in page.message.text()
    page.import_()  # kept already: asked, answered yes, replaced
    assert "Imported" in page.message.text()
    target.write_text("no front matter")
    page.import_()
    assert "Not done" in page.message.text() and "no prompt" in page.message.text()


def test_the_preview_says_where_the_chosen_agent_reads_it_and_whether_it_can_replace(qapp, page):
    page.new()
    page.name.setText("Swap")
    page.text.setPlainText("Be terse.")
    page.replace.setChecked(True)
    page.save()
    choose(page, "Swap")
    page.preview_agent.setCurrentIndex(page.preview_agent.findData("claude"))
    assert page.preview.text().startswith("claude: replaces the agent's built-in prompt: --system-prompt")
    page.preview_agent.setCurrentIndex(page.preview_agent.findData("goose"))
    assert "appended" in page.preview.text() and "goose cannot" in page.preview.text()


def test_every_buttons_command_is_on_the_right_click_menu(qapp, page):
    choose(page, "Code review")
    entries = page.menu_entries()
    buttons = [entry for entry in entries if entry is not None]
    assert set(buttons) == {page.new_button, page.duplicate_button, page.export_button, page.import_button,
                            page.delete_button}
    menu = widgets.menu_of(page.list)
    texts = [action.text() for action in menu.actions() if not action.isSeparator()]
    assert {"New", "Duplicate…", "Export…", "Import…", "Delete…"} <= set(texts)
    assert not [action for action in menu.actions() if action.text() == "Delete…"][0].isEnabled()


def test_the_page_is_in_the_navigation_under_manage_and_builds(qapp):
    manage = dict((title, pages) for title, pages in ui.SECTIONS)["Manage"]
    assert ("prompts", "Prompts") in manage and "prompts" in ui.BUILD_ORDER
    assert "prompts" in ui.PAGES or ("prompts", "Prompts") in ui.PAGES


def test_the_board_has_instructions_and_first_prompt_beside_the_use_case(qapp, window):
    board = window.board
    window.show_page("board")
    inspect(qapp, board, "agent")
    labels = [label for label, _ in form_rows(board)]
    assert labels.index("Use case") < labels.index("Instructions") < labels.index("First prompt") < labels.index("Model")
    assert board.instructions_combo.findData("Code review") >= 0 or board.instructions_combo.count() >= 1
    assert board.first_prompt_combo.isEditable()


def test_choosing_instructions_and_a_first_prompt_is_two_options_and_one_undo_each(qapp, window):
    board = window.board
    window.show_page("board")
    inspect(qapp, board, "agent")
    wait_for(qapp, lambda: board.instructions_combo.findData("Code review") >= 0)
    board.instructions_combo.setCurrentIndex(board.instructions_combo.findData("Code review"))
    board.instructions_combo.activated.emit(board.instructions_combo.currentIndex())
    assert "--instructions" in board.command_text() and "Code review" in board.command_text()
    wait_for(qapp, lambda: not board.inspect_timer.isActive())
    board.first_prompt_combo.setCurrentText("Review the last commit")
    board.first_prompt_combo.lineEdit().editingFinished.emit()
    assert "--prompt" in board.command_text()
    board.undo_group.undo()
    assert "--prompt" not in board.command_text() and "--instructions" in board.command_text()
    board.undo_group.undo()
    assert "--instructions" not in board.command_text()
    # a command line with both put on the board shows them in the two choosers
    board.take_start("claude", ["--instructions", "Security audit", "--prompt", "Security audit task"])
    inspect(qapp, board, "agent")
    assert board.instructions_combo.currentData() == "Security audit"
    assert board.first_prompt_combo.currentText() == "Security audit task"


def test_a_team_members_role_says_it_can_be_a_saved_prompt(qapp):
    from sandbox_ai_app import team_page
    source = Path(team_page.__file__).read_text()
    assert "the name of a prompt of your library" in source


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_the_page_needs_no_more_width_than_the_smallest_window_gives_it(qapp, env, language):
    """Review 0.2.78 (d): the list's five buttons in one row and the checkbox's long text made the page 900-1000 px wide: at
    640 x 480 the editor was beyond a horizontal scroll bar. The buttons wrap, the checkbox is short."""
    from sandbox_ai_app import i18n
    i18n.set_language(language)
    try:
        page = prompts_page.PromptsPage(backend.SandboxAI())
        try:
            assert page.minimumSizeHint().width() <= 520, f"{language}: {page.minimumSizeHint().width()} px"
        finally:
            page.deleteLater()
            qapp.processEvents()
    finally:
        i18n.set_language("en")


# -- a host's library: the same page, asked over SSH (remote parity P6) --

def test_a_hosts_prompt_library_is_listed_and_changed_on_that_host(qapp, env, monkeypatch):
    import json
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])
    asked = []
    real = sai.host_run

    def host_run(name, *args, timeout=120, input=None, limit=None):
        asked.append((name, args, input))
        if name == "local":
            return real(name, *args, timeout=timeout, input=input)
        if args[:2] == ("prompts", "list"):
            return 0, json.dumps([{"id": "far-review", "name": "Far review", "kind": "task", "builtin": False,
                                   "replaces_builtin": False, "description": "kept on ct1", "source": "yours"}]), ""
        if args[:2] == ("prompts", "show"):
            return 0, json.dumps({"id": "far-review", "name": "Far review", "kind": "task", "builtin": False,
                                  "replaces_builtin": False, "description": "kept on ct1", "text": "look twice"}), ""
        return 0, "ok\n", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    page = prompts_page.PromptsPage(sai)
    page.refresh()
    assert page.host() == "local" and asked[-1][0] == "local" and "Far review" not in names(page)
    page.hosts.set_host("ct1")
    page.host_changed()
    assert names(page) == ["Far review"] and asked[-1][:2] == ("ct1", ("prompts", "list", "-j"))
    choose(page, "Far review")
    assert ("ct1", ("prompts", "show", "far-review", "-j"), None) in asked or \
        any(name == "ct1" and args[:2] == ("prompts", "show") for name, args, _ in asked)
    # Save: on that host, the text on standard input (never an argument of the command there)
    page.new()
    page.name.setText("Mine there")
    page.text.setPlainText("a secret plan")
    page.save()
    host, words, sent = next(one for one in reversed(asked) if one[1][:2] == ("prompts", "save"))
    assert host == "ct1" and sent == "a secret plan" and "a secret plan" not in words
    assert words[words.index("--file") + 1] == "-" and "--text" not in words
    # Import, Duplicate, Delete, Export: there too
    page.import_text("---\nname: x\n---\nbody\n", replace=False)
    assert asked[-2][:2] == ("ct1", ("prompts", "import", "-")) and asked[-2][2].startswith("---")
    assert not [one for one in asked if one[0] == "local" and one[1][:2] in (("prompts", "save"), ("prompts", "import"))]
    assert not (library(env) / "mine-there.md").exists(), "nothing lands on this machine"
    page.deleteLater()
