"""The "every MCP server" test start out of the box (0.2.86, user report 2026-12-21: "das hat bisher noch NIE
funktioniert"): the first task reaches every agent in its CLI's own form (OpenCode 2 read a bare text as its project
folder: ENAMETOOLONG, chdir '/work' -> 'This sandbox ...'), through the app's real Board paths offscreen."""
import importlib.util
import os
import shlex
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, presets  # noqa: E402

CORE = Path(B.__file__).resolve().parents[3] / "sandbox"
pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

# A long task of several lines, as the mcp-all preset's (an @, a leading "-" and quotes on purpose).
TASK = ("This sandbox has every MCP server of the catalogs, to test each of them. Go through them one by one:\n"
        "list the servers and their tools, then call one harmless tool of each server (read-only: a \"lookup\").\n\n"
        "Write what you find to /work/mcp-check.md as a table - one row per server, the failures first. " * 6)


def launcher_presets():
    spec = importlib.util.spec_from_file_location("presets_for_out_of_box_086", CORE / "presets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("agent", B.AGENTS)
def test_the_first_task_reaches_each_agent_as_the_launcher_gives_it(agent):
    """The app's form of a first task is the launcher's own (presets.prompt_args) for every agent - never a bare
    text where the agent's CLI reads a positional argument as a path (OpenCode 2: its project folder)."""
    expected = launcher_presets().prompt_args({"prompt": TASK}, agent)
    assert B.task_args(agent, TASK) == expected
    assert B.task_of(agent, expected) == TASK  # (read back: switching agents keeps it)
    if agent in ("opencode", "opencode2"):
        assert expected[:1] == ["--prompt"]


@pytest.mark.parametrize("before", ["claude", "opencode", "qwen"])
def test_switching_the_agent_to_opencode2_keeps_the_task_a_prompt(before):
    """The Board's agent switched to OpenCode 2 (the user's start): its task is --prompt TEXT, not the project."""
    props = {"agent": before, "arguments": shlex.join(B.task_args(before, TASK))}
    B.switch_agent(props, "opencode2")
    assert shlex.split(props["arguments"]) == ["--prompt", TASK]


def test_a_preset_board_for_opencode2_gives_its_task_as_a_prompt(tmp_path):
    """presets.build -> the board's start argv (the app's real path): the agent's arguments are --prompt TEXT."""
    sai = backend.SandboxAI()
    preset = presets.Preset(id="mcp-test", title="MCP test", description="", category="simple", prompt=TASK)
    board = presets.build(sai, preset, tmp_path, agent="opencode2")
    agent, _options, agent_args = B.start_argv(sai, board)
    assert agent == "opencode2" and agent_args == ["--prompt", TASK]


# --- the workspace of a preset that names it as a value: the project's folder by default --------------------------

def workspace_preset(sai):
    """A sandbox-ai preset as mcp-all is: --workspace {workspace} (a folder value without a default), the servers'
    /work the start's workspace."""
    return presets.from_sandbox_ai(sai, {
        "format": "sandbox-ai preset", "version": 1, "id": "mcp-test", "title": "Every MCP server", "description": "",
        "category": "testing", "prompt": TASK,
        "options": ["--workspace", "{workspace}", "--mcp-mount", "*:/work=workspace"],
        "values": {"workspace": {"label": "The folder the agent gets", "kind": "folder"}}})


def workspaces_of(argv):
    return [argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "--workspace"]


def test_a_preset_whose_workspace_is_a_value_gets_the_projects_folder(tmp_path):
    """User 2026-12-21: "warum wird denn nicht per default der tatsächliche Projektfolder genommen??" - the board of
    the project's folder fills the preset's workspace value with it (on this machine and as a host's folder alike),
    unless the human gave another."""
    sai = backend.SandboxAI()
    preset = workspace_preset(sai)
    for values in (None, {}):
        board = presets.build(sai, preset, str(tmp_path), agent="opencode2", values=values)
        assert workspaces_of(B.start_argv(sai, board)[1]) == [str(tmp_path)] and not B.placeholders(board)
    # a start on another host: the board's folder there (what preset_folder gives), never this machine's
    board = presets.build(sai, preset, "/srv/projects/demo", agent="opencode2", values={}, host="lab")
    assert workspaces_of(B.start_argv(sai, board)[1]) == ["/srv/projects/demo"]
    own = tmp_path / "other"
    board = presets.build(sai, preset, str(tmp_path), agent="opencode2", values={"<folder:workspace>": str(own)})
    assert workspaces_of(B.start_argv(sai, board)[1]) == [str(own)]
    # no project: left to fill in (asked at the start), never a path that cannot exist
    board = presets.build(sai, preset, None, agent="opencode2", values={})
    assert B.placeholders(board) and "/work" not in workspaces_of(B.start_argv(sai, board)[1])


def test_the_fill_in_form_offers_the_projects_folder_for_the_workspace(qapp, tmp_path):
    from sandbox_ai_app.preset_gallery import PlaceholderForm
    sai = backend.SandboxAI()
    form = PlaceholderForm(sai, workspace_preset(sai), None, agent="opencode2", folder=str(tmp_path))
    assert form.values()["<folder:workspace>"] == str(tmp_path)
    form.deleteLater()


@pytest.mark.parametrize("path", ["/work", "/work/project", "/workspaces/peers"])
def test_a_folder_value_that_is_the_sandboxs_own_path_is_refused_before_the_start(qapp, path, monkeypatch):
    """/work is where the sandbox sees its workspace, not a folder of the machine: given as one, the form says so
    and keeps the value from the start (the launcher said "Workspace /work does not exist and cannot be created")."""
    from sandbox_ai_app import widgets
    from sandbox_ai_app.preset_gallery import PlaceholderForm
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(os.path, "isdir", lambda p, real=os.path.isdir: False if str(p).startswith("/work") else
                        real(p))
    sai = backend.SandboxAI()
    form = PlaceholderForm(sai, workspace_preset(sai), None, agent="opencode2")
    form.fields["<folder:workspace>"].edit.setText(path)
    form.accept()
    assert form.result() != form.DialogCode.Accepted
    (said,) = [text for title, text, _ in widgets.SHOWN]
    assert said.startswith(path + ": ") and "the sandbox" in said, said
    form.deleteLater()


@pytest.fixture
def page(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    from sandbox_ai_app import widgets
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    from sandbox_ai_app.board_view import BoardPage
    view = BoardPage(backend.SandboxAI(), lambda argv, title, embedded=None, cwd=None: None,
                     lambda: {"board_grid": 20})
    yield view
    view.deleteLater()


def test_the_boards_new_from_preset_gives_the_project_folder_as_workspace(page, tmp_path, monkeypatch):
    """The Board's real path (New from preset… with its values form answered): the project open on the page is the
    preset's workspace in the start's argv."""
    project = tmp_path / "project"
    project.mkdir()
    page.directory = str(project)
    monkeypatch.setattr(page, "check_prerequisites", lambda *a, **k: False)  # (no host's needs read here)
    board = page.new_from_preset(workspace_preset(page.sai), {})
    assert board is not None
    assert workspaces_of(B.start_argv(page.sai, page.board)[1]) == [str(project)]


# --- the Board with many MCP servers: zoom in and out always work ------------------------------------------------

def wheel(view, up=True):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    center = QPointF(view.viewport().rect().center())
    event = QWheelEvent(center, QPointF(view.viewport().mapToGlobal(center.toPoint())), QPoint(0, 0),
                        QPoint(0, 120 if up else -120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                        Qt.ScrollPhase.NoScrollPhase, False)
    view.wheelEvent(event)


def key(view, which):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, which, Qt.KeyboardModifier.ControlModifier))


def test_a_board_of_45_mcp_servers_zooms_in_and_out_after_fit(page):
    """User 2026-12-21: "wenn das board viele mcp server hat scheint man nicht mehr reinzoomen zu können" - fit put
    the view below the zoom's fixed floor (0.2), and every step from there was refused, also zooming in."""
    from PySide6.QtCore import Qt
    page.resize(1000, 700)
    page.show()
    for number in range(45):
        page.add_node("mcp", name=f"server-{number}")
    page.fit()
    view = page.view
    fitted = view.transform().m11()
    assert fitted < 0.2, f"the case: fit below the old floor ({fitted})"
    wheel(view, up=True)
    assert view.transform().m11() > fitted, "Ctrl+wheel zooms in"
    page.zoom_in_button.click() if hasattr(page, "zoom_in_button") else view.zoom(1.2)
    inner = view.transform().m11()
    key(view, Qt.Key.Key_Minus)
    assert view.transform().m11() < inner, "Ctrl+- zooms out"
    for _ in range(40):
        wheel(view, up=False)
    floor = view.transform().m11()
    assert 0 < floor <= fitted, "out to the whole board (fit) at least, never to nothing"
    key(view, Qt.Key.Key_Plus)
    assert view.transform().m11() > floor, "and in again from there"
    for _ in range(60):
        key(view, Qt.Key.Key_Equal)
    assert 3.9 <= view.transform().m11() <= 4.0 + 1e-6, "in up to 400 %"
    key(view, Qt.Key.Key_0)
    assert abs(view.transform().m11() - 1.0) < 1e-6, "Ctrl+0: 100 %"
