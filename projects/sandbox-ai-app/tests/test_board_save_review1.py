"""Board review 1 of 2 (saving and losing configs): what Apply writes, what a draft keeps, what a preset keeps."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def page(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    from sandbox_ai_app.board_view import BoardPage
    started = []
    made = []

    def make():
        view = BoardPage(backend.SandboxAI(), lambda argv, title, embedded=None, cwd=None:
                         started.append((argv, title, embedded, cwd)), lambda: {"board_grid": 20})
        view.started = started
        made.append(view)
        return view
    first = make()
    first.make = make
    yield first
    for view in made:
        view.deleteLater()


def applied(page, wait):
    """Apply, answered yes: the question shown, the file written."""
    widgets.SHOWN.clear()
    assert page.apply()
    question = next(text for title, text, _ in widgets.SHOWN if title == "Write and trust")
    assert wait(lambda: not widgets.busy(page), 60)
    return question


def project_with(tmp_path, document, name="project"):
    folder = tmp_path / name
    folder.mkdir()
    (folder / ".sandbox-ai.json").write_text(document if isinstance(document, str) else json.dumps(document))
    return folder


def replaced_copies(tmp_path):
    folder = tmp_path / "config" / "sandbox-ai" / "app" / "replaced"
    return sorted(folder.glob("*.json")) if folder.is_dir() else []


def test_apply_over_a_file_changed_meanwhile_says_so_and_keeps_its_copy(page, tmp_path, wait):
    """The agent (or another window, the approvals page) wrote the project file after the board was read from it:
    Apply replaces it with the board - never without a word, and what it held is kept."""
    folder = project_with(tmp_path, {"version": 1, "agent": "claude", "options": ["--memory", "4g"]})
    assert page.open_project(str(folder), quiet=True)
    changed = json.dumps({"version": 1, "agent": "claude", "options": ["--memory", "4g", "--allow-npm"]})
    (folder / ".sandbox-ai.json").write_text(changed)
    page.set_prop(page.board.first("network").id, "--allow-pypi", True)
    question = applied(page, wait)
    assert "not the version this board was read from" in question, question
    assert [c.read_text() for c in replaced_copies(tmp_path)] == [changed]
    assert "--allow-pypi" in (folder / ".sandbox-ai.json").read_text()


def test_apply_over_a_file_that_could_not_be_used_says_so_and_keeps_its_copy(page, tmp_path, wait):
    broken = '{"version": 1, "agent": "claude", "options": ["--memory", "4g"],}'  # (a trailing comma: no JSON)
    folder = project_with(tmp_path, broken)
    assert page.open_project(str(folder), quiet=True) is False  # (shown as the folder's own new board)
    page.set_prop(page.board.first("network").id, "--allow-pypi", True)
    question = applied(page, wait)
    assert "not the version this board was read from" in question, question
    assert [c.read_text() for c in replaced_copies(tmp_path)] == [broken]


def test_apply_names_the_keys_it_does_not_write(page, tmp_path, wait):
    original = {"version": 1, "agent": "claude", "options": ["--memory", "4g"], "future_key": {"a": 1}}
    folder = project_with(tmp_path, original)
    assert page.open_project(str(folder), quiet=True)
    page.set_prop(page.board.first("network").id, "--allow-pypi", True)
    question = applied(page, wait)
    assert "future_key" in question and "does not know" in question, question
    assert [json.loads(c.read_text()) for c in replaced_copies(tmp_path)] == [original]
    assert "future_key" not in (folder / ".sandbox-ai.json").read_text()


def test_apply_over_the_file_the_board_was_read_from_asks_nothing_more(page, tmp_path, wait):
    folder = tmp_path / "project"
    folder.mkdir()
    page.sai.write_project(folder, {"version": 1, "agent": "claude", "options": ["--memory", "4g"]})  # (trusted)
    assert page.open_project(str(folder), quiet=True)
    page.set_prop(page.board.first("network").id, "--allow-pypi", True)
    question = applied(page, wait)
    assert "read from" not in question and not replaced_copies(tmp_path)
    page.set_prop(page.board.first("network").id, "--allow-npm", True)  # (and again, after the first Apply)
    question = applied(page, wait)
    assert "read from" not in question and not replaced_copies(tmp_path)


# -- the state file: bounded on the way in, as it is on the way out --


def test_a_state_larger_than_the_app_reads_is_never_written_over_a_good_file(qapp, tmp_path, monkeypatch):
    """state.LIMIT is what the next start reads; a larger file was moved aside there as damaged - every draft of every
    project with it. What cannot be read again is not written: the last good file stays."""
    from sandbox_ai_app import state
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    first = state.State()
    first.set("kept", "yes")
    assert first.flush()
    good = state.state_file().read_bytes()
    first.data["big"] = ["x" * 1000] * 5000
    assert len(json.dumps(first.data)) > state.LIMIT
    assert first.flush() is False
    assert state.state_file().read_bytes() == good
    again = state.State()
    assert again.problem is None and again.get("kept", "") == "yes"


# -- a preset kept from a board, and the board made from it --

from test_board_review1_corpus import generate  # noqa: E402
from sandbox_ai_app import presets as PR  # noqa: E402


@pytest.fixture(scope="module")
def sai():
    return backend.SandboxAI()


def comparable(sai, board):
    """What the board starts, as the launcher's options with their values: the project file's own keys are options
    too (a preset holds them as such)."""
    agent, _, agent_args = B.values(board, sai)
    # (of two flags that undo each other only the last counts, as the launcher reads them: a board made from argv keeps
    # only that one - board review 2, last_of_opposed)
    argv = B.last_of_opposed(B.document_argv(board) + B.to_argv(sai, board))
    values, unknown = backend.values_from_argv(list(B._options(sai).values()), argv, backend.canonical_of(sai))
    values = {k: (sorted(v) if isinstance(v, list) else v) for k, v in values.items()}
    return agent, values, unknown, agent_args, B.project_rules(board)


@pytest.mark.parametrize("seed", range(200))
def test_a_preset_made_from_a_board_builds_the_same_start(sai, seed):
    board = generate(sai, seed)
    try:
        preset = PR.from_board(sai, board, "t", keep=True)
    except ValueError as exc:
        pytest.skip(str(exc)[:60])
    again = PR.build(sai, preset, directory=None)
    before, after = comparable(sai, board), comparable(sai, again)
    for index, (a, b) in enumerate(zip(before, after)):
        if a != b and isinstance(a, dict):
            a, b = ({k: v for k, v in a.items() if a.get(k) != b.get(k)}, {k: v for k, v in b.items() if a.get(k) != b.get(k)})
        assert a == b, (index, a, b)


def test_a_project_opened_again_does_not_drop_the_unapplied_changes_kept_for_it_unasked(page, tmp_path, monkeypatch):
    """Change folder > Load it (and every open of a project folder that is not the one shown) read the project's file
    and replaced the board kept for it - its unapplied changes with it, without a question."""
    first = project_with(tmp_path, {"version": 1, "agent": "claude", "options": ["--memory", "4g"]}, "first")
    second = project_with(tmp_path, {"version": 1, "agent": "claude", "options": ["--memory", "2g"]}, "second")
    assert page.open_project(str(first), quiet=True)
    assert page.open_project(str(second), quiet=True)
    page.set_prop(page.board.first("network").id, "--allow-pypi", True)  # (an edit of the second, not applied)
    page.activate(str(first))
    assert page.dirty_for(str(second))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # (asked: No)
    widgets.SHOWN.clear()
    assert page.open_project(str(second), quiet=True)
    assert any(title == "Changes not applied" for title, _, _ in widgets.SHOWN), widgets.SHOWN
    assert page.directory == str(second) and page.dirty(), "its kept board is shown, as it was left"
    assert page.board.first("network").props.get("--allow-pypi") is True


def test_saving_into_your_preset_keeps_what_its_placeholders_say(sai, tmp_path, monkeypatch):
    """A preset of yours (imported: its file may say more than the board does) with a placeholder that is offered
    from your images and follows no other: Save into your preset (the board made from it, saved over it) kept only
    its label and hint."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    marker = "<text:site>"
    mark = PR.Placeholder(marker, "The site", "its name", follows="", default="", names="image")
    preset = PR.Preset("mine-1", "Mine", "d", "simple", "advanced", ("--allow-host", marker), user=True, source="mine",
                       placeholders=(mark,))
    board = PR.build(sai, preset)
    assert [m for m, _ in B.placeholders(board)] == [marker]
    saved = PR.from_board(sai, board, "Mine", "d", "simple", ident="mine-1", like=preset)
    assert [(p.marker, p.label, p.hint, p.names) for p in saved.placeholders] == [(marker, "The site", "its name",
                                                                                   "image")]
    assert saved.difficulty == "advanced"
    PR.add_mine(sai, saved)  # (and what is stored is read again as it was)
    stored = {p.id: p for p in PR.load_mine(sai)[0]}["mine-1"]
    assert [(p.marker, p.label, p.hint, p.names) for p in stored.placeholders] == [(marker, "The site", "its name",
                                                                                    "image")]
