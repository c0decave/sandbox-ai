"""Review of the 0.2.86 start fixes (user report 2026-12-21, "opencode2 + Melious GLM 5.3 + all MCP servers": "das hat
bisher noch NIE funktioniert"): what was still broken around them, each through the app's real paths."""
import os
import re

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, presets as PR, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

# The mcp-all preset's shape: its workspace a folder value, every server with a /work gets the start's workspace (a
# word of sandbox-ai's own, never a folder), the memory server a folder of its own.
MCP_ALL = {"format": "sandbox-ai preset", "version": 1, "id": "mcp-test", "title": "Every MCP server",
           "description": "", "category": "testing", "prompt": "Test each server.",
           "options": ["--workspace", "{workspace}", "--mcp", "exec", "--mcp", "files",
                       "--mcp-mount", "*:/work=workspace", "--mcp-mount", "exec:/work=workspace:rw",
                       "--mcp-mount", "files:/work=exchange", "--mcp-mount", "memory:/data={brain}:rw"],
           "values": {"workspace": {"label": "The folder the agent gets", "kind": "folder"},
                      "brain": {"label": "The memory server's folder", "kind": "folder", "optional": True,
                                "default": "~/.local/share/sandbox-ai-mcp-all/brain"}}}

# What the launcher sets itself for one start (hidden from its --help): never the human's.
INTERNAL = ["--workspaces-as-given", "--start-id", "a1b2c3", "--tmux-socket-dir", "/run/user/1000/sai/tmux",
            "--pod-name", "agent-sandbox-claude-1", "--last-config", "--no-first-prompt",
            "--dns-lists-allow", "example.org", "--mcp-approvals-dir", "/run/user/1000/sai/approvals"]
INTERNAL_NAMES = {word for word in INTERNAL if word.startswith("--")}


def test_saving_a_board_as_a_preset_keeps_the_mcp_servers_workspace_words():
    """Save as preset… of the mcp-all board: `--mcp-mount exec:/work=workspace` is the start's workspace (a word of
    sandbox-ai's own, as exchange, empty and default are) - it became five folders to fill in, each labelled
    "Folder of the MCP server exec (/work)", which a human fills in with /work (or a folder named "workspace")."""
    sai = backend.SandboxAI()
    preset = PR.from_sandbox_ai(sai, MCP_ALL)
    board = PR.build(sai, preset, "/srv/projects/demo", agent="opencode2", values={"<folder:brain>": "/srv/brain"},
                     host="local")
    for keep in (False, True):
        mine = PR.from_board(sai, board, "Mine", keep=keep)
        words = [o for o in mine.options if "/work=" in o]
        assert sorted(words) == sorted(["*:/work=workspace", "exec:/work=workspace:rw", "files:/work=exchange"]), \
            (keep, words)
        folders = {p.marker: p.default for p in mine.placeholders if p.kind == "folder"}
        assert not any(default in ("workspace", "exchange", "empty", "default") for default in folders.values()), \
            folders
        assert not any("work" in marker and marker != "<folder:workspace>" for marker in folders), folders
        # the memory server's own folder is one of this machine's: a value of the preset (its path kept with KEEP)
        assert any("memory" in marker for marker in folders), folders


@pytest.mark.parametrize("word", ["exchange", "empty", "workspace", "default"])
def test_folder_placeholders_leave_every_mcp_folder_word_as_it_is(word):
    options = ["--mcp-mount", f"exec:/work={word}", "--mcp-mount", f"exec:/work={word}:rw"]
    out, found = PR.folder_placeholders(options, keep=True)
    assert out == options and found == []


def test_a_recorded_start_never_brings_the_launchers_own_options_onto_the_board():
    """A session's recorded start (its session.json: the app's --workspaces-as-given; a resume's --start-id,
    --last-config, --no-first-prompt ...) as a board (seed_start, New project on the Board from this sandbox, Save as
    preset of a session): none of them stays - Apply would write them into the project file (which the launcher
    refuses: CONFIG_FORBIDDEN) and a start on a host would be told its sandbox-ai "does not know" them."""
    sai = backend.SandboxAI()
    board = B.from_argv(sai, "claude", ["--workspace", "/srv/projects/demo", *INTERNAL, "--mcp", "exec"], [])
    _agent, argv, _args = B.start_argv(sai, board)
    assert not INTERNAL_NAMES & {word.partition("=")[0] for word in argv}, argv
    assert "--mcp" in argv and "/srv/projects/demo" in argv
    file_start = B.file_start_argv(sai, board)  # (a start from its project file: what is passed beside it)
    assert not INTERNAL_NAMES & {word.partition("=")[0] for word in file_start}, file_start
    assert backend.without_internal(INTERNAL) == []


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
    view = BoardPage(backend.SandboxAI(), lambda argv, title, embedded=None, cwd=None: None,
                     lambda: {"board_grid": 20})
    yield view
    view.deleteLater()


def test_new_project_on_the_board_from_a_session_leaves_the_launchers_own_options_out(page):
    """New from this sandbox › New project on the Board (BoardPage.new_from_start, the real entry point)."""
    assert page.new_from_start("local", "claude", ["--workspace", "/srv/projects/demo", *INTERNAL], [], "demo")
    argv = B.start_argv(page.sai, page.board)[1]
    assert not INTERNAL_NAMES & {word.partition("=")[0] for word in argv}, argv


def test_a_projects_board_seeded_with_its_sessions_start_leaves_them_out(page, tmp_path):
    """The board of a project shown with the start of its session (seed_start: Show on the Board, the Expert view)."""
    project = tmp_path / "project"
    project.mkdir()
    page.directory = str(project)
    assert page.seed_start(str(project), "claude", ["--workspace", str(project), *INTERNAL, "--mcp", "exec"])
    argv = B.start_argv(page.sai, page.board)[1]
    assert not INTERNAL_NAMES & {word.partition("=")[0] for word in argv}, argv


# --- a first task that starts with "-": never read as an option of the agent's CLI --------------------------------

@pytest.mark.parametrize("agent", B.AGENTS)
def test_a_task_that_starts_with_a_dash_stays_the_task(agent):
    """"-v is wrong in the README: fix it" as Claude Code's argument (commander) or OpenCode's --prompt value (yargs)
    was read as the options -v ...; a space first keeps it text, and reading it back gives the task as typed."""
    text = "-v is wrong in the README: fix it\nzweite Zeile: ä ö ü 🚀"
    args = B.task_args(agent, text)
    (word,) = [w for w in args if "fix it" in w]
    index = args.index(word)
    assert not word.startswith("-") or (index and args[index - 1] == "--") or \
        re.match(r"--[a-z-]+=", word), (agent, args)
    assert B.task_of(agent, args) == text, (agent, args)


# --- the fill-in form: the human decides (user rule 2026-11-16), a host's /work is that host's to have ------------

def test_a_sandbox_path_on_another_host_is_asked_about_not_refused(qapp, monkeypatch):
    """/work typed for a start on another host: that host may have such a folder (this machine cannot look): the form
    says what /work usually is and lets the human keep it - never a refusal of what only that host knows."""
    from sandbox_ai_app import preset_gallery
    from sandbox_ai_app.preset_gallery import PlaceholderForm
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = backend.SandboxAI()
    asked = []
    answer = [False]
    monkeypatch.setattr(preset_gallery, "confirm", lambda parent, title, text, accept, **kw: (
        asked.append((title, text, accept)), answer[0])[1], raising=False)
    form = PlaceholderForm(sai, PR.from_sandbox_ai(sai, MCP_ALL), None, agent="opencode2", host="lab")
    form.fields["<folder:workspace>"].edit.setText("/work")
    form.accept()
    assert asked and form.result() != form.DialogCode.Accepted, "asked; No keeps the form open"
    (title, text, accept), = asked
    assert text.startswith("/work: ") and len(text) < 200, text
    answer[0] = True
    form.accept()
    assert form.result() == form.DialogCode.Accepted, "the human's yes: taken"
    assert form.values()["<folder:workspace>"] == "/work"
    form.deleteLater()



@pytest.mark.parametrize("language, words", [("en", "not a folder on this computer"),
                                             ("de", "kein Ordner auf diesem Rechner. Wählen Sie hier")])
def test_a_sandbox_path_on_this_computer_is_said_in_a_whole_text_of_its_own(qapp, monkeypatch, language, words):
    """/workspaces/... typed for a start on this computer (where it is not): refused with a text of its own - never "this computer" slotted into
    the other host's sentence (a language whose grammar the slot breaks)."""
    from sandbox_ai_app import i18n, preset_gallery
    from sandbox_ai_app.preset_gallery import PlaceholderForm
    said = []
    monkeypatch.setattr(preset_gallery, "warn", lambda parent, title, text, *a, **kw: said.append(text),
                        raising=False)
    sai = backend.SandboxAI()
    before = i18n.language()
    i18n.set_language(language)
    try:
        form = PlaceholderForm(sai, PR.from_sandbox_ai(sai, MCP_ALL), None, agent="opencode2", host="local")
        form.fields["<folder:workspace>"].edit.setText("/workspaces/not-here")
        form.accept()
    finally:
        i18n.set_language(before)
    assert said and said[0].startswith("/workspaces/not-here: ") and words in said[0], said
    assert form.result() != form.DialogCode.Accepted, "the form stays"
    form.deleteLater()

# --- the Board's zoom: a trackpad's pinch zooms as Ctrl+wheel does (macOS, Wayland) --------------------------------

def test_a_pinch_zooms_the_board(page):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QNativeGestureEvent, QPointingDevice
    page.resize(1000, 700)
    page.show()
    for number in range(45):
        page.add_node("mcp", name=f"server-{number}")
    page.fit()
    view = page.view
    before = view.transform().m11()
    center = QPointF(view.viewport().rect().center())
    event = QNativeGestureEvent(Qt.NativeGestureType.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(), 2,
                                center, center, QPointF(view.viewport().mapToGlobal(center.toPoint())), 0.25,
                                QPointF(0, 0))
    view.viewportEvent(event)
    assert view.transform().m11() > before * 1.2, (before, view.transform().m11())
    event = QNativeGestureEvent(Qt.NativeGestureType.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(), 2,
                                center, center, QPointF(view.viewport().mapToGlobal(center.toPoint())), -0.5,
                                QPointF(0, 0))
    inner = view.transform().m11()
    view.viewportEvent(event)
    assert 0 < view.transform().m11() < inner


def test_an_option_the_launcher_hides_but_every_host_knows_is_never_named_unknown():
    """--workspace-name (a session's named workspace, sandbox-ai 0.1.92) is hidden from --help as the launcher's own
    are: a host's --help without it does not make it "unknown" there."""
    sai = backend.SandboxAI()
    known = {"--workspace", "--mcp", "--mode"}
    assert backend.unknown_options(sai.options(), ["--workspace", "/srv/d", "--workspace-name", "docs=/srv/e"],
                                   known) == []
    assert backend.unknown_options(sai.options(), ["--toolchain", "go"], known) == ["--toolchain"], \
        "an option a host truly lacks is still named"
