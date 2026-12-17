"""What the user ran into in live use of the app, end to end: the app's own pages and backend running the real
sandbox-ai of SANDBOX_AI_HOME (its dry runs, builds, listings, catalogs) as subprocesses, with only Podman, tmux and npm
faked on PATH (sandbox-ai's tests/live_fakes.py: a per-user image store, as rootless Podman keeps one). One test per
report, named after it, its error line quoted."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, prerequisites, terminal, widgets  # noqa: E402
from test_projects import env, window  # noqa: E402,F401 - shared fixtures

HOME = os.environ.get("SANDBOX_AI_HOME")
pytestmark = pytest.mark.skipif(not HOME, reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
# A private preset folder with the Tor presets the user ran (tor-researcher, tor-research-v2): only where it is given.
PRIVATE_PRESETS = Path(os.environ.get("SANDBOX_AI_PRIVATE_PRESETS") or "/nonexistent")


def live_fakes():
    spec = importlib.util.spec_from_file_location("live_fakes_for_app", Path(HOME) / "tests/live_fakes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def at_once(function, *args, done, **kwargs):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001
        return done(None, exc)
    return done(result, None)


@pytest.fixture
def user(qapp, tmp_path, monkeypatch):
    """The app run by an ordinary user: their HOME, XDG folders and own Podman image store, the fakes on PATH; the
    app's calls of sandbox-ai run the real one."""
    host = live_fakes().Host(tmp_path)
    for name in ("SANDBOX_AI_NO_AUTO_BUILD", "SANDBOX_AI_MCP_NO_IMAGE_CHECK"):
        monkeypatch.delenv(name, raising=False)
    for name, value in host.env.items():
        if name.startswith(("FAKE_", "XDG_", "SANDBOX_AI_BUILD")) or name in ("HOME", "PATH"):
            monkeypatch.setenv(name, value)
    monkeypatch.chdir(host.workspace)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(prerequisites, "background", at_once)
    monkeypatch.setattr(terminal, "available", lambda web=None: (True, ""))
    return host


@pytest.fixture
def board_page(user, monkeypatch):
    from sandbox_ai_app import board_view
    from sandbox_ai_app.board_view import BoardPage
    monkeypatch.setattr(board_view, "background", at_once)
    started = []
    page = BoardPage(backend.SandboxAI(), lambda argv, title, **kw: started.append(argv),
                     lambda: {"board_grid": 20})
    page.started = started
    page.tabs = []
    page.prerequisite_terminal = lambda: (lambda argv, title, ended: page.tabs.append((argv, title, ended)) or True)

    def show(agent, options=()):
        board = B.from_argv(page.sai, agent, list(options), [], workspaces=[str(user.workspace)])
        page.set_board(board, user.workspace)
        page.check()
        return page
    page.show_board = show
    yield page
    page.deleteLater()


def as_user(user, argv):
    """ARGV (sandbox-ai's Python first) run as the ordinary user USER is where the tests run as root (live_fakes:
    its python3 shim; the launcher refuses root)."""
    return [str(user.bin / "python3"), *argv[1:]] if user.shimmed else list(argv)


def run_tab(argv, env=None):
    """What a terminal tab of the app runs (prerequisites.CHAIN's steps), run here as the app's user."""
    return subprocess.run(argv, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL, env=env)


# --- A: "Podman failed (exit status 125) before the sandbox started: Error: localhost/qwen-sandbox:latest: image not
# known"; later "The image of qwen (localhost/qwen-sandbox:latest) is not built on this host … sandbox-ai build qwen" --

def test_qwen_image_not_known_the_check_accepts(board_page, user):
    """User: 'The image of qwen (localhost/qwen-sandbox:latest) is not built on this host … sandbox-ai build qwen'
    from the app before a start. The Board's check (the launcher's dry run) and the Start page's accept a start whose
    agent image is not built yet: the start builds it - nothing refuses, nothing is offered, nothing built yet."""
    page = board_page.show_board("qwen")
    assert page.verdict.text() == "The launcher accepts these options.", page.verdict.text()
    assert page.build_button.isHidden() and page.errors() == []
    plan, message = page.sai.dry_run("qwen", ["--workspace", str(user.workspace)])
    assert plan is not None and plan["image"] == "localhost/qwen-sandbox:latest"
    assert "the start builds it first (sandbox-ai build qwen)" in message
    assert user.builds() == [] and user.images() == {}


def test_qwen_image_other_store_build_now_is_offered(board_page, user, monkeypatch):
    """User: 'The image of qwen (...) is not built on this host …' although root's `podman images` listed it. Where the
    launcher still refuses (no build at a start: SANDBOX_AI_NO_AUTO_BUILD), its message names Podman's store and the
    user - and the Board still offers Build now for it, which builds into this user's own store, as this user."""
    monkeypatch.setenv("SANDBOX_AI_NO_AUTO_BUILD", "1")
    page = board_page.show_board("qwen")
    plan, message = page.sai.dry_run("qwen", ["--workspace", str(user.workspace)])
    assert plan is None and f"(Podman's image store: {user.store}, user " in message, message
    assert B.build_offers(message) == [["build", "qwen"]]
    assert not page.build_button.isHidden() and page.build_commands == [["build", "qwen"]]
    page.build_button.click()
    (argv, title, ended), = page.tabs
    steps = json.loads(argv[-1])
    assert [step[0] for step in steps] == ["build qwen"]
    assert steps[0][1][:3] == [page.sai.command()[0], "-I", page.sai.command()[2]], "sandbox-ai itself, no sudo"
    assert not any(word in ("sudo", "pkexec", "su") for word in steps[0][1])
    result = run_tab(steps[0][1])
    assert result.returncode == 0, result.stderr
    assert "localhost/qwen-sandbox:latest" in user.images()


def test_qwen_image_built_meanwhile_starts(board_page, user, monkeypatch):
    """User: built qwen's image as the user, and the app 'still said not built once (unexplained), later the session
    ran'. The Board's refusal was its check from before the build; Start checks again first and starts."""
    monkeypatch.setenv("SANDBOX_AI_NO_AUTO_BUILD", "1")
    page = board_page.show_board("qwen")
    assert page.errors(), "refused: the image is not there yet"
    user.add_image("localhost/qwen-sandbox:latest")  # built meanwhile, in a terminal
    page.start()
    assert not [text for title, text, _ in widgets.SHOWN if title == "Not started"], widgets.SHOWN
    assert page.started and page.started[-1][-1] != "--dry-run"


def test_variant_name_at_agent_build_now(board_page, user, monkeypatch):
    """A variant whose name two agents have (tor of dsh, tor of claude) is built as NAME@AGENT: Build now takes it."""
    message = ("agent-sandbox: The image of dsh (localhost/dsh-sandbox-tor:latest) is not built on this host (Podman's "
               f"image store: {user.store}, user u) (nothing is pulled at a start): sandbox-ai build --variant tor@dsh")
    assert B.build_offers(message) == [["build", "--variant", "tor@dsh"]]
    remote = ("The image of qwen (localhost/qwen-sandbox:latest) is not built on this host (Podman at "
              "unix:///run/x.sock) (nothing is pulled at a start): sandbox-ai build qwen")
    assert B.build_offers(remote) == [], "another machine's Podman: a build here would not help"


# --- B: "Der Launcher lehnt ab: agent-sandbox: The image of dsh (localhost/dsh-sandbox-tor:latest) is not built on this
# host (nothing is pulled at a start): sandbox-ai build --variant tor" -----------------------------------------------

def old_tor_variant(user):
    live_fakes().old_tor_variant(user)


def test_dsh_tor_variant_refused(board_page, user):
    """User: 'Der Launcher lehnt ab: agent-sandbox: The image of dsh (localhost/dsh-sandbox-tor:latest) is not built on
    this host … sandbox-ai build --variant tor', and the variant was not in the app's image list. The old variant
    (images/tor, dsh) is listed on the Images page with its agent; a Board start asks to build it, builds it in a tab
    as the user into the user's own store (sandbox-ai build --variant tor), and goes on; the check accepts it."""
    old_tor_variant(user)
    from sandbox_ai_app.images_page import ImagesPage
    images = ImagesPage(board_page.sai, lambda *a, **kw: None)
    images.images_listed(*board_page.sai.call("images", "--json"))
    rows = [tuple(images.images.item(row, column).text() for column in range(3))
            for row in range(images.images.rowCount())]
    assert ("tor", "dsh", "not built") in rows, rows
    images.deleteLater()
    page = board_page.show_board("dsh", ["--image-variant", "tor"])
    assert page.verdict.text() == "The launcher accepts these options.", page.verdict.text()
    assert page.start() is False  # preparing first: the variant is built in a tab
    (argv, title, ended), = page.tabs
    steps = json.loads(argv[-1])
    assert steps[0][1][-3:] == ["build", "--variant", "tor"] and "sudo" not in steps[0][1]
    assert run_tab(steps[0][1]).returncode == 0
    assert "localhost/dsh-sandbox-tor:latest" in user.images()
    ended(0)
    assert page.started, "the start goes on once it is built"


# --- the user's private presets tor-researcher and tor-research-v2 ---------------------------------------------------

@pytest.fixture
def tor_user(user):
    if not (PRIVATE_PRESETS / "tor-researcher.json").is_file():
        pytest.skip("SANDBOX_AI_PRIVATE_PRESETS names no folder with the Tor presets")
    assert user.run("presets", "dirs", "add", PRIVATE_PRESETS).returncode == 0
    assert user.run("vpn", "add", "tor-net", "--tor").returncode == 0
    assert user.run("mcp", "add", "mcp:duckduckgo", "--network", "full", "--no-pull").returncode == 0
    image = json.loads((user.home / ".config/sandbox-ai/mcp.json").read_text())["duckduckgo"]["image"]
    user.add_image(image)
    return user


def gallery_preset(sai, name):
    from sandbox_ai_app import presets as P
    found, problems = P.sandbox_ai_presets(sai)
    return next(p for p in found if p.name == name)


@pytest.mark.parametrize("agent", ["claude", "opencode", "dsh", "qwen"])
def test_tor_researcher_needs_no_variant(board_page, tor_user, agent):
    """User (B): the preset tor-researcher's board set --image-variant {variant} (default tor); with dsh the launcher
    refused. Loaded from the private preset folder as the gallery loads it, its board (the agent changed to claude,
    opencode, dsh or qwen) has no variant, and the launcher accepts it."""
    from sandbox_ai_app import presets as P
    preset = gallery_preset(board_page.sai, "tor-researcher")
    names = dict(preset.value_names)
    values = {p.marker: "tor-net" if names.get(p.marker) == "vpn" else "x" if names.get(p.marker) == "question"
              else p.default for p in preset.placeholders}  # as the form fills it in: the defaults, optional ones empty
    board = P.build(board_page.sai, preset, str(tor_user.workspace), agent=agent, values=values)
    board.first("agent").props["agent"] = agent
    argv = B.launcher_argv(board_page.sai, board)
    assert "--image-variant" not in argv and not B.placeholders(board), argv
    plan, message = board_page.sai.dry_run(agent, argv)
    assert plan is not None, message
    assert plan["image"] == f"localhost/{agent}-sandbox:latest"


def test_tor_researcher_starts_once_everything_is_there(board_page, tor_user, monkeypatch):
    """User (B, after the fixes): a start of the tor-researcher board - its VPN profile and MCP server there - must
    start. The app read what the start needs (prerequisites: --vpn, --mcp) and, everything there, remembered the
    wrong thing as done: it read it again and called the start again, without end - nothing ever started."""
    from sandbox_ai_app import board_view
    reads = []
    real = board_page.sai.host_vpn_profiles
    monkeypatch.setattr(board_page.sai, "host_vpn_profiles", lambda host: reads.append(host) or real(host))
    calls = {"n": 0}
    real_background = board_view.background

    def bounded(function, *args, done, **kwargs):  # (an endless loop is a failure here, not a hang)
        calls["n"] += 1
        assert calls["n"] < 50, "the start reads its needs again and again"
        return real_background(function, *args, done=done, **kwargs)
    monkeypatch.setattr(prerequisites, "background", bounded)
    page = board_page.show_board("claude", ["--vpn", "tor-net", "--mcp", "duckduckgo"])
    assert page.verdict.text() == "The launcher accepts these options.", page.verdict.text()
    page.start()
    assert len(page.started) == 1 and len(reads) == 1, (page.started, reads)


def test_tor_research_v2_variant_per_agent(board_page, tor_user):
    """tor-research-v2's crawl-tools variant (tor-research) is one per agent: for dsh, without one, the start says how
    to make it (sandbox-ai images new tor-research --from dsh) and starts nothing; made for dsh and opencode, Start
    asks to build dsh's (tor-research@dsh) and builds it into the user's own store."""
    page = board_page.show_board("dsh", ["--image-variant", "tor-research"])
    assert page.start() is False
    said = "\n".join(text for _, text, _ in widgets.SHOWN)
    assert "Image variant tor-research" in said and "--from dsh" in said, said
    for owner in ("opencode", "dsh"):
        assert tor_user.run("images", "new", "tor-research", "--from", owner).returncode == 0
    widgets.SHOWN.clear()
    page.prerequisites_done = None
    page.check()
    assert page.verdict.text() == "The launcher accepts these options.", page.verdict.text()
    page.start()
    (argv, title, ended), = page.tabs
    steps = json.loads(argv[-1])
    assert steps[0][1][-3:] == ["build", "--variant", "tor-research@dsh"]
    assert run_tab(steps[0][1]).returncode == 0
    assert "localhost/dsh-sandbox-tor-research:latest" in tor_user.images()
    assert "localhost/opencode-sandbox-tor-research:latest" not in tor_user.images()


# --- C: the app started a running session a second time ('is running; attach with…', exit 1) --------------------------

def test_second_start_attaches(qapp, user, monkeypatch):
    """User: the app started a running session a second time: 'is running; attach with…', exit status 1. A start with
    the name of a session the Sessions page knows running opens `sandbox-ai session attach NAME` instead."""
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (True, ""))
    window = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    try:
        if window.tray is not None:
            window.tray.hide()
            window.tray = None
        opened = []
        monkeypatch.setattr(window.terminals, "open", lambda argv, title, directory=None, done=None: opened.append(argv))
        window.sandboxes.instances = {"session:q1": backend.Instance("session", "session:q1", "q1", session="q1",
                                                                     agent="qwen", state="running")}
        window.in_terminal(window.sai.launch_argv("qwen", [], session="q1"), "qwen (q1)", embedded=True)
        assert opened[-1] == window.sai.command("session", "attach", "q1")
    finally:
        window.shutdown()
        window.close()
        window.deleteLater()


# --- D: "exiftool: needs --mount /work=HOST" when the Board added the MCP server ------------------------------------

def test_exiftool_needs_folder(board_page, user, monkeypatch):
    """User: the Board's adding exiftool failed with 'sandbox-ai mcp: exiftool needs --mount /work=HOST'. Read from
    sandbox-ai's real catalogs; since the folder defaults (0.1.214) its /work is the start's workspace by default:
    nothing is asked, and `mcp add exiftool` goes without --mount - never refused for the folder. With the default
    cleared by the start (--mcp-mount exiftool:/work=), the folder is asked for (the start's workspace offered) and
    passed as --mount."""
    page = board_page
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "workspace")
    page.prerequisite_argv = lambda: ["--workspace", str(user.workspace), "--mcp", "exiftool"]
    page.prerequisite_terminal = lambda: None
    ran = []
    real = page.sai.host_run
    monkeypatch.setattr(page.sai, "host_run", lambda host, *args, **kw: ran.append(args) or real(host, *args, **kw))
    page.provide({"--mcp": ["exiftool"]}, [], "local", ("local", "{}"), None, "start",
                 context=page.prerequisite_context(), agent="claude")
    assert ("mcp", "add", "exiftool") in ran, (ran, widgets.SHOWN)
    assert not [text for title, text, _ in widgets.SHOWN if title == "MCP server exiftool"], widgets.SHOWN
    assert not [text for _title, text, _ in widgets.SHOWN if "needs --mount" in str(text)], widgets.SHOWN
    ran.clear()
    page.prerequisite_argv = lambda: ["--workspace", str(user.workspace), "--mcp", "exiftool", "--mcp-mount",
                                      "exiftool:/work="]
    page.provide({"--mcp": ["exiftool"]}, [], "local", ("local", "{}"), None, "start",
                 context=page.prerequisite_context(), agent="claude")
    assert ("mcp", "add", "exiftool", "--mount", f"/work={user.workspace}") in ran, (ran, widgets.SHOWN)
    question = next(text for title, text, _ in widgets.SHOWN if title == "MCP server exiftool")
    assert "/work" in question


# --- E: "15:19:11 WARNING board: Was der Start braucht, wird noch vorbereitet…" ---------------------------------------

@pytest.fixture
def entries():
    """Every entry of the app's log from now on, as the log window gets them."""
    from sandbox_ai_app import applog
    got = []
    applog.add_listener(got.append)
    yield got
    applog.remove_listener(got.append)


def in_window(page):
    """The Board in a stand-in for the window: its Terminals page with the tab of the preparation, show_page."""
    import types
    holder = QtWidgets.QWidget()
    holder.pages, holder.current = [], []
    holder.show_page = holder.pages.append
    holder.terminals = types.SimpleNamespace(views=lambda: [view for view in holder.views],
                                             tabs=types.SimpleNamespace(setCurrentWidget=holder.current.append))
    holder.views = []
    page.setParent(holder)
    return holder


def test_preparing_says_what_and_how_far(board_page, user, entries):
    """User: '15:19:11 WARNING board: Was der Start braucht, wird noch vorbereitet…' - 'da sollte stehen was noch
    vorbereitet wird und Progress'; then 'was der Start braucht… ja was braucht er denn???' and 'ich drücke auf
    Starten und nichts passiert und keine Infos'. A Board start that needs dsh's variant tor built: the check says
    in plain words what the start needs and what is missing; the Board shows what is prepared, with a bar per item
    and one for the whole, fed from the terminal tab's real `sandbox-ai build` output; Start pressed again says what
    runs, as information and once; a click on the line (on the Board, or in the log window) opens the tab."""
    import types
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from sandbox_ai_app import logview
    old_tor_variant(user)
    page = board_page.show_board("dsh", ["--image-variant", "tor"])
    holder = in_window(page)
    assert page.start() is False
    (argv, title, ended), = page.tabs
    said = [(e["level"], e["message"]) for e in entries if e["where"] == "board"]
    assert ("INFO", "The start needs on this computer: image variant tor of dsh. Missing: image variant tor of dsh (not "
                    "built).") in said, said
    panel = page.preparing_panel
    assert not panel.isHidden()
    assert panel.line.text() == "Preparing (1 of 1): building the image variant tor", panel.line.text()
    assert [label.text() for label in panel.labels] == ["image variant tor: waiting"]
    # Start again (twice) while it is prepared: what runs, at INFO, once - never the bare "still being prepared".
    del entries[:]
    assert page.start() is False and page.start() is False
    still = [(e["level"], e["message"]) for e in entries if e["where"] == "board"]
    line = ("INFO", "Still preparing (1 of 1): building the image variant tor. The start goes on when it is done.")
    assert still.count(line) == 1, still  # (the Start requests themselves are logged too, since logging round 1)
    assert not [e for e in entries if e["level"] == "WARNING"], entries
    # The tab runs: the real sandbox-ai build (Podman faked) through CHAIN, which writes how far it is.
    result = run_tab(argv)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "(step 1/1)" in result.stdout, result.stdout
    page.preparing_tick()
    item, = page.preparation.items
    assert item.state == "done" and item.step == (1, 1), vars(item)
    assert panel.bars[0].value() == panel.bars[0].maximum() and panel.overall.value() == panel.overall.maximum()
    # Its line opens the terminal tab where it runs: on the Board, and in the log window.
    view = types.SimpleNamespace(argv=list(argv), setFocus=lambda: None)
    holder.views.append(view)
    QTest.mouseClick(panel.line, Qt.MouseButton.LeftButton)
    assert holder.pages == ["terminals"] and holder.current == [view]
    log = logview.LogPanel()
    line = next(logview.line_of(e) for e in entries if e["message"].startswith("Still preparing (1 of 1)"))
    assert log.click_line(line) and holder.current == [view, view]
    log.deleteLater()
    ended(0)
    assert panel.isHidden() and page.preparation is None
    assert page.started, "the start goes on once it is built"
    assert "localhost/dsh-sandbox-tor:latest" in user.images()
    page.setParent(None)
    holder.deleteLater()


def test_start_held_says_what_is_missing_and_offers_it(board_page, user, monkeypatch):
    """User: 'ich drücke auf Starten und nichts passiert und keine Infos'. A start held because something it needs
    is not made (the build of dsh's variant tor declined) says so on the Board, not only in the log, with the button
    that makes it: Build now builds it in a terminal tab without asking again."""
    old_tor_variant(user)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # (the build is declined)
    page = board_page.show_board("dsh", ["--image-variant", "tor"])
    assert page.start() is False and page.tabs == [] and not page.started
    panel = page.preparing_panel
    assert not panel.isHidden()
    assert panel.line.text() == "Not started: the start needs what is not there yet."
    assert [label.text() for label in panel.labels] == [
        "Image variant tor: not built (sandbox-ai build --variant NAME)."]
    assert [button.text() for button in panel.buttons] == ["Build now"]
    panel.buttons[0].click()
    (argv, title, ended), = page.tabs  # (no question: AUTO_ANSWER still declines one)
    steps = json.loads(argv[-1])
    assert steps[0][1][-3:] == ["build", "--variant", "tor"]
    assert panel.line.text() == "Preparing (1 of 1): building the image variant tor"
    assert run_tab(argv).returncode == 0
    ended(0)
    assert panel.isHidden() and "localhost/dsh-sandbox-tor:latest" in user.images()


# --- "agent-sandbox: --session manages its own state; drop --state-dir/--probe" (2026-11-29) --------------------------

def test_a_session_start_with_a_home_folder_of_your_own_starts(board_page, user):
    """User: 'ich kann in der app keine sessions mehr starten: agent-sandbox: --session manages its own state; drop
    --state-dir/--probe ... und es ist auch nicht ersichtlich woher das eigentlich kommt'. Every Start of the app is a
    session; a board whose HOME and login keeps a HOME folder of yours was refused at each. Now the session's HOME is
    that folder: the start the Board's tab runs gets as far as its pod."""
    user.add_image("localhost/qwen-sandbox:latest")
    home = user.directory / "my-home"
    page = board_page.show_board("qwen", ["--state-dir", str(home)])
    page.start(session="s1")
    assert page.started, widgets.SHOWN
    argv = page.started[-1]
    assert argv[argv.index("--session") + 1] == "s1" and str(home) in argv, argv
    result = run_tab(as_user(user, argv))
    assert "manages its own state" not in result.stderr, result.stderr[-2000:]
    assert user.stopped_at() is not None, result.stderr[-2000:]  # (its supervisor got as far as its pod)
    assert home.is_dir()


def test_a_probe_on_the_board_starts_no_session(board_page, user):
    """User: '--session manages its own state; drop --state-dir/--probe'. A probe (only the isolation, no agent)
    starts no session, so the app passes no --session with it (the launcher refuses the two together, naming --probe
    and where it came from)."""
    user.add_image("localhost/qwen-sandbox:latest")
    page = board_page.show_board("qwen", ["--probe"])
    page.start(session="s2")
    assert page.started, widgets.SHOWN
    argv = page.started[-1]
    assert "--probe" in argv and "--session" not in argv, argv
    result = run_tab(as_user(user, argv))
    assert "starts no session" not in result.stderr and "manages its own state" not in result.stderr, result.stderr


def test_a_workspace_of_this_machine_refused_on_another_host_is_said_so(user, tmp_path):
    """User: 'Der Launcher lehnt ab: agent-sandbox: Workspace .../c0de/redot does not exist and cannot be created: /srv
    is not writable for you ... stimmt nicht ab home ist /srv writeable'. The board's check ran on its host, which has
    no such folder: the verdict says that the folder is one of this machine and the board starts on that host."""
    here = tmp_path / "c0de"
    here.mkdir()
    refusal = (f"agent-sandbox: Workspace {here}/redot does not exist and cannot be created on this machine (coding-101):"
               " /srv/example is not there, and /srv (the nearest folder that is there) is not writable for you.")
    assert B.folder_of_this_machine(refusal, "local") == ""
    assert B.folder_of_this_machine(refusal.replace(str(here), "/nowhere/here"), "coding-101") == ""
    said = B.folder_of_this_machine(refusal.replace("/redot", ""), "coding-101")
    assert said == (f"{here} is a folder of this machine, and the board starts on coding-101, where it is not there: "
                    "choose a folder of coding-101 as the workspace, or start on this machine."), said
    assert backend.session_of_start(["--probe"], "s1") is None and backend.session_of_start(["-n"], "s1") is None
    assert backend.session_of_start(["--workspace", "/w"], "s1") == "s1"
    assert backend.session_of_start(["--", "--probe"], "s1") == "s1"  # (an agent's own argument)


# --- "Der Launcher lehnt ab: sandbox-ai: unknown command ''" - "irgendwie wird manchmal der agent durch etwas ersetzt
# was es nicht gibt ''" (2026-11-29) -----------------------------------------------------------------------------------

def test_the_board_of_a_running_session_whose_project_names_no_agent_takes_the_sessions_agent(board_page, user,
                                                                                                monkeypatch):
    """User 2026-12-13: "Board zeigen" on a running session (opencode with a Melious LLM server) said "This start names
    no agent": its project file has no "agent", and where what the session runs with could not be shown (another host,
    an older sandbox-ai, a slow read) the project's board stayed - with no agent. The session runs an agent: the
    board's check and its Start take that one (the project file is not changed by looking)."""
    user.add_image("localhost/opencode-sandbox:latest")
    ran = []
    real = board_page.sai.command

    def command(*args):
        argv = real(*args)
        ran.append(argv[3:])
        return argv
    monkeypatch.setattr(board_page.sai, "command", command)
    board = B.from_project(board_page.sai, {"version": 1, "options": []}, user.workspace)
    board_page.set_board(board, user.workspace)
    board_page.running_session_agent("local", user.workspace, "opencode")
    board_page.check()
    assert "names no agent" not in board_page.verdict.text(), board_page.verdict.text()
    assert any(args and args[0] == "opencode" for args in ran), ran
    assert B.values(board_page.board)[0] == "", "looking changes nothing"
    board_page.start(session="s6")
    assert not [title for title, _, _ in widgets.SHOWN if title == "Choose an agent"], widgets.SHOWN
    assert board_page.started and board_page.started[-1][3] == "opencode", (board_page.started, widgets.SHOWN)
    # another project shown: its board's empty agent is its own again
    other = user.workspace.parent / "other-project"
    other.mkdir()
    board_page.set_board(B.from_project(board_page.sai, {"version": 1, "options": []}, other), other)
    board_page.check()
    assert "names no agent" in board_page.verdict.text(), board_page.verdict.text()


def test_a_board_without_an_agent_sends_no_empty_command_and_offers_the_agents(board_page, user, monkeypatch):
    """User: 'Der Launcher lehnt ab: sandbox-ai: unknown command ''' and 'irgendwie wird manchmal der agent durch etwas
    ersetzt was es nicht gibt '''. A project file without "agent" made a board whose agent was "" (its part showed the
    first agent, claude): its check and its Start ran `sandbox-ai '' ...`. Now nothing with an empty command is ever
    run: the check says the board names no agent, its part says "(no agent chosen)", and Start offers the agents -
    the one chosen goes onto the board and the start goes on with it."""
    from sandbox_ai_app import board_view
    user.add_image("localhost/qwen-sandbox:latest")
    ran = []
    real = board_page.sai.command

    def command(*args):
        argv = real(*args)  # (what is run: an empty command raises before)
        ran.append(argv[3:])
        return argv
    monkeypatch.setattr(board_page.sai, "command", command)
    board = B.from_project(board_page.sai, {"version": 1, "options": []}, user.workspace)
    board_page.set_board(board, user.workspace)
    board_page.check()
    assert not [args for args in ran if args and not str(args[0]).strip()], ran
    assert "names no agent" in board_page.verdict.text(), board_page.verdict.text()
    assert "unknown command" not in board_page.verdict.text()
    combo = QtWidgets.QComboBox()
    board_view.fill_agent_combo(combo, board_page.sai, "")
    assert combo.currentText() == "(no agent chosen)" and board_view.combo_agent(combo) == ""
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "qwen")
    board_page.start(session="s4")
    asked = [text for title, text, _ in widgets.SHOWN if title == "Choose an agent"]
    assert asked and "names no agent" in asked[0], widgets.SHOWN
    assert B.values(board_page.board)[0] == "qwen"
    assert board_page.started and board_page.started[-1][3] == "qwen", (board_page.started, widgets.SHOWN)
    with pytest.raises(backend.NoAgent, match="names no agent"):
        board_page.sai.launch_argv("", [], session="s5")
    with pytest.raises(backend.NoAgent):
        board_page.sai.host_terminal("coding-101", "", "--dry-run")
    said = run_tab(board_page.sai.command("hosts", "run", "nowhere", "--", ""))
    assert "unknown command ''" not in said.stderr


# --- 'Das Board hat das eigene Regelwerk des Projekts (.sandbox-ai.json "rules"): Es gilt nur für Starts auf diesem
# Rechner. Geben Sie es auf coding-101 dort als Regelwerk-Datei an (--rules DATEI) ...' (2026-11-29) ------------------

RULESET = {"version": 1, "http": [{"id": "no-paste", "host": "pastebin.com", "methods": ["*"], "path": "/**",
                                   "decision": "deny"}]}


def test_a_board_with_the_projects_ruleset_starts_on_another_host(board_page, user, monkeypatch, tmp_path):
    """User: 'Das Board hat das eigene Regelwerk des Projekts (.sandbox-ai.json "rules"): Es gilt nur für Starts auf
    diesem Rechner. Geben Sie es auf coding-101 dort als Regelwerk-Datei an (--rules DATEI), oder starten Sie auf
    diesem Rechner. <-- moment was? warum kann das auf einem anderen host nicht gestartet werden'. The ruleset is
    copied to that host over its SSH connection by itself (no question), the check and the start there pass it as
    --rules, and the log and the Board say so in one line each."""
    other = live_fakes().Host(tmp_path / "other", user="other")
    other.add_image("localhost/qwen-sandbox:latest")
    user.route_ssh("other@coding-101", other)
    for name in ("FAKE_SSH_ROUTES", "FAKE_SSH_PYTHON", "SANDBOX_AI_SSH_MULTIPLEX"):
        monkeypatch.setenv(name, user.env[name])
    assert run_tab(board_page.sai.command("hosts", "add", "coding-101", "other@coding-101")).returncode == 0
    page = board_page
    board = B.from_project(page.sai, {"version": 1, "agent": "qwen", "options": [], "rules": RULESET},
                           other.workspace)
    page.set_board(board, other.workspace)
    page.host_choice.reload()
    assert page.host_choice.choose("coding-101") is not False and page.host() == "coding-101"
    page.check()
    there = page.rules_there("coding-101")
    assert there and Path(there).parent == other.home / ".config/sandbox-ai/received-rules", page.verdict.text()
    assert json.loads(Path(there).read_text()) == RULESET
    assert "The project's ruleset holds there too" in page.verdict.text(), page.verdict.text()
    page.start()  # (no session: what is there under its name is looked up in a thread of its own)
    assert not [text for title, text, _ in widgets.SHOWN if title == "Not started"], widgets.SHOWN
    argv = page.started[-1]
    assert argv[0].endswith("ssh") or "ssh" in os.path.basename(argv[0]), argv
    assert "--rules" in argv[-1] and there in argv[-1], argv


def test_an_approval_answer_that_fails_is_a_notice_not_a_box(qapp, tmp_path, monkeypatch):
    """User 2026-11-17: "sandbox-ai approvals: proxy.example.org has no address (on this host: No address associated
    with hostname)" came in a box with OK, after a box that asked first. Now: no question, no box - a short notice in
    the error colour that goes by itself, the text kept in the page's note line (the real page, its real answer path;
    only sandbox-ai's reply is given)."""
    import time
    from sandbox_ai_app import pages, short_notices
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(short_notices, "SHOWN", [])
    run = tmp_path / "runtime" / "sandbox-ai" / "runs" / "claude-1"
    (run / "approvals").mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run": "claude-1", "agent": "claude", "pid": os.getpid(),
                                              "workspace": str(tmp_path), "session_dir": str(tmp_path),
                                              "started": "2026-11-17T04:00:00Z", "ask_timeout": 60}))
    (run / "approvals" / "1763352000-1-1.json").write_text(json.dumps({
        "id": "1763352000-1-1", "kind": "dns", "name": "proxy.example.org", "timeout": 60,
        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))
    sai = backend.SandboxAI()
    why = ("sandbox-ai approvals: proxy.example.org has no address (on this host: No address associated with "
           "hostname): there is nothing to allow")
    monkeypatch.setattr(sai, "answer", lambda *a, **k: (1, "", why))
    page = pages.ApprovalsPage(sai, interval=0, remote_interval=0)
    try:
        page.open.selectRow(0)
        page.allow_run_button.click()
        deadline = time.monotonic() + 10
        while page.answers and time.monotonic() < deadline:
            qapp.processEvents()
        assert widgets.SHOWN == [], "no box"
        assert short_notices.SHOWN and "has no address" in short_notices.SHOWN[-1][1]
        assert "has no address" in page.message.text()
    finally:
        page.timer.stop()
        page.blocked.timer.stop()
        page.deleteLater()


# --- "Nicht beantwortet: sandbox-ai approvals: no open question 1795961618-347965308-6; see sandbox-ai approvals
# list" (user 2026-11-29): one click on ten http questions of mcp-search, ten ERROR notices, the same ten again ------

MCP_IDS = [f"17959616{14 + n // 3:02d}-347965308-{n}" for n in range(1, 11)]


def mcp_search_questions(home, runtime):
    """Ten http questions of MCP server search's own sandbox (run mcp-search, kind mcp: its proxy asks into the run's
    folder) and the server's state directory beside it (its gateway's folder, listed as mcp-search by sandbox-ai
    too). Returns the run's approvals folder."""
    import time
    run = Path(runtime) / "sandbox-ai" / "runs" / "mcp-search"
    (run / "approvals").mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run": "mcp-search", "agent": "mcp", "backend": "podman",
                                              "kind": "mcp", "pid": os.getpid(), "workspace": str(home),
                                              "name": None, "session": None, "pod": "agent-mcp-search",
                                              "started": "2026-11-29T14:13:00Z", "ask_timeout": 60}))
    (Path(home) / ".local/state/sandbox-ai/mcp/search/approvals").mkdir(parents=True)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for ident in MCP_IDS:
        (run / "approvals" / f"{ident}.json").write_text(json.dumps({
            "id": ident, "time": stamp, "timeout": 60, "kind": "http", "method": "GET", "host": "searx.example.org",
            "path": f"/search?q={ident[-2:]}", "url": f"https://searx.example.org/search?q={ident[-2:]}",
            "rule": "reads", "ruleset": "rules.json"}))
    return run / "approvals"


def settle(qapp, page, seconds=60):
    import time
    deadline = time.monotonic() + seconds
    while page.answers and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()
    return not page.answers


def test_ten_mcp_server_questions_are_answered_in_its_own_run_by_one_click(user, qapp, monkeypatch):
    """User: '15:13:55 ERROR notice: Nicht beantwortet: sandbox-ai approvals: no open question
    1795961618-347965308-6; see sandbox-ai approvals list' - ten for one click, every http question of mcp-search
    refused by sandbox-ai although the app listed it (its sandbox's run and its state directory are both mcp-search;
    sandbox-ai looked only in the second). The real page, the real backend, the real sandbox-ai: every question is
    answered in the run's own folder, one result is said, no notice of an error."""
    from sandbox_ai_app import pages, short_notices
    monkeypatch.setattr(short_notices, "SHOWN", [])
    asks = mcp_search_questions(user.home, user.runtime)
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    try:
        page.poll()
        assert sorted(key[2] for key in page.open_keys()) == sorted(MCP_IDS)
        page.open.selectAll()
        page.allow_button.click()
        assert settle(qapp, page)
        for ident in MCP_IDS:
            answer = json.loads((asks / f"{ident}.answer").read_text())
            assert (answer["decision"], answer["scope"]) == ("allow", "once"), ident
        assert not any(title == "Not answered" for title, _ in short_notices.SHOWN), short_notices.SHOWN
        assert page.message.text() == "Allowed once.", page.message.text()
    finally:
        page.timer.stop()
        page.blocked.timer.stop()
        page.deleteLater()


def test_questions_gone_before_their_answer_count_as_done_quietly_and_are_not_sent_again(qapp, tmp_path, monkeypatch):
    """User: '15:13:55 ERROR notice: Nicht beantwortet: sandbox-ai approvals: no open question
    1795961618-347965308-6; see sandbox-ai approvals list', ten of them, and a second later the same ten answers
    were sent again. A question sandbox-ai no longer has open (answered elsewhere, withdrawn, its sandbox ended) is
    done: no notice in the error colour, one line that says how many, and none of them is sent a second time."""
    import time
    from sandbox_ai_app import pages, short_notices
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(short_notices, "SHOWN", [])
    mcp_search_questions(tmp_path / "home", tmp_path / "runtime")
    sai = backend.SandboxAI()
    calls = []

    def answer(ident, decision, scope="once", **_):
        calls.append(ident)
        return 1, "", f"sandbox-ai approvals: no open question {ident}; see sandbox-ai approvals list\n"
    monkeypatch.setattr(sai, "answer", answer)
    page = pages.ApprovalsPage(sai, interval=0, remote_interval=0)
    try:
        page.poll()
        page.open.selectAll()
        page.allow_button.click()
        assert settle(qapp, page)
        assert sorted(calls) == sorted(MCP_IDS)
        assert not any(title == "Not answered" for title, _ in short_notices.SHOWN), short_notices.SHOWN
        said = page.message.text()
        assert "no open question" not in said and "10" in said, said
        # Clicked again (as the user did, a second later): nothing is sent twice.
        time.sleep(pages.FRESH_CLICK)
        page.open.selectAll()
        page.allow_button.click()
        assert settle(qapp, page)
        assert len(calls) == len(MCP_IDS), calls
    finally:
        page.timer.stop()
        page.blocked.timer.stop()
        page.deleteLater()


# --- "wir haben IMMER WIEDER probleme mit unserer mcp servern, aber weder in den mcp logs noch in anderen sieht man
# was das problem ist. z.b. radare2 ist da aber man kann dateien nicht öffnen lassen" (user 2026-11-29) -------------

def test_the_mcp_page_log_shows_why_radare2_could_not_open_a_file(qapp, tmp_path, monkeypatch):
    """User: 'radare2 ist da aber man kann dateien nicht öffnen lassen' - and no log said why. The MCP page's Log…
    of the server selected shows `sandbox-ai mcp logs NAME` of the host shown (the real page, the real backend, the
    real sandbox-ai): the server's own error output, its failed calls with their error text, why it ended."""
    from sandbox_ai_app import ui
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    config = tmp_path / "config" / "sandbox-ai" / "mcp.json"
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"radare2": {"image": "ghcr.io/c0decave/sandbox-ai-mcp-radare2@sha256:" + "1" * 64,
                                              "network": "none", "source": "mcp:radare2", "catalog": "CAT",
                                              "signed_by": None}}))
    state = tmp_path / "state" / "sandbox-ai" / "mcp" / "radare2"
    state.mkdir(parents=True)
    (state / "supervisor.log").write_text(
        "mcp-server: [ERROR] open_file: Failed to open file /work/r2probe/true: no such file in this server's "
        "container. This server opens files below /work only\n")
    (state / "mcp-calls.jsonl").write_text(json.dumps({
        "time": "2026-11-29T15:01:02Z", "server": "radare2", "event": "result", "id": 3, "tool": "open_file",
        "is_error": True, "why": "Failed to open file /work/r2probe/true: no such file in this server's container."})
        + "\n")
    monkeypatch.setattr(ui, "background", lambda function, *args, done, **kw: done(function(*args), None))
    shown = []
    monkeypatch.setattr(widgets, "show_text_window", lambda parent, title, text, *a, **k: shown.append((title, text)))
    page = ui.McpPage(backend.SandboxAI())
    try:
        row = next(r for r in range(page.servers.rowCount()) if page.servers.item(r, 0).text() == "radare2")
        page.servers.selectRow(row)
        assert page.log_button.isEnabled()
        page.log_button.click()
        (title, text), = shown
        assert "radare2" in title
        assert "mcp-server: [ERROR] open_file: Failed to open file /work/r2probe/true" in text, text
        assert "open_file: Failed to open file /work/r2probe/true: no such file in this server's container." in text
        assert str(state / "supervisor.log") in text
    finally:
        page.close()


def test_markdown_outline_click_marks_the_heading_clicked(qapp, tmp_path):
    from test_files_markdown_gfm import view_of
    """User 2026-11-29: "in dem markdown viewer vom dateimanager, wenn man manchmal im toc links auf etwas klickt,
    geht der hauptbereich zwar dorthin aber die markierung im linken toc rutscht um eins nach oben"."""
    text = ("# Title\n\n## Short\n\none line\n\n## Next right after\n\n### Deeper\n\n" + "line\n\n" * 20 +
            "## Middle\n\n" + "line\n\n" * 40 + "## Near the end\n\nline\n\n## Last\n\nend\n")
    view = view_of(qapp, tmp_path, text)
    for row in [*range(view.outline.count()), *reversed(range(view.outline.count()))]:
        item = view.outline.item(row)
        view.outline.setCurrentItem(item)
        view.outline.itemClicked.emit(item)
        qapp.processEvents()
        assert view.outline.currentRow() == row, f"clicked {item.text().strip()!r}, marked " \
            f"{view.outline.currentItem().text().strip()!r}"
    view.browser.verticalScrollBar().setValue(0)
    qapp.processEvents()
    assert view.outline.currentRow() == 0, "scrolled by hand: the heading being read again"


def test_terminal_tab_file_manager_fills_while_open(env, window, monkeypatch):  # noqa: F811
    """User 2026-11-29: "dateimanager im terminals bereich -> seine ordner werden gelesen aber nie passiert was ???
    das ist ein bug" - the tab menu's File manager said "Reading its folders…" and stayed so until opened again."""
    from test_tab_run_actions import running
    from sandbox_ai_app import ui
    instance = running(window)
    page = window.sandboxes
    page.folders_known.pop(instance.key, None)
    reads = []
    monkeypatch.setattr(ui, "background", lambda function, *args, done=None, **kw: reads.append(done))
    terminals = window.built("terminals") or window.show_page("terminals") or window.built("terminals")
    group = terminals.files_entry(instance)
    menu = widgets.context_menu(terminals, [group])
    try:
        [sub] = [action.menu() for action in menu.actions() if action.menu() is not None]
        assert [a.text() for a in sub.actions()] == ["Reading its folders…"]
        assert len(reads) == 1, "one read of its folders"
        reads[0]([{"kind": "workspace", "path": "/srv/web", "why": None},
                  {"kind": "run-dir", "path": "/s/sessions/web", "why": None}], None)
        assert [(a.text(), a.isEnabled()) for a in sub.actions()] == [
            ("Workspace: /srv/web", True), ("Session folder: /s/sessions/web", True),
            ("Copy session folder path", True)], "filled where it is open"
        opened = []
        monkeypatch.setattr(page, "folder_request", lambda path, host="local": opened.append((host, path)))
        sub.actions()[0].trigger()
        assert opened == [("local", "/srv/web")]
    finally:
        menu.deleteLater()
    menu = widgets.context_menu(terminals, [terminals.files_entry(instance)])
    try:
        [sub] = [action.menu() for action in menu.actions() if action.menu() is not None]
        assert sub.actions()[0].text() == "Workspace: /srv/web", "opened again: as read"
    finally:
        menu.deleteLater()


def test_sessions_columns_sized_by_hand_stay(env, window, qapp, monkeypatch):  # noqa: F811
    """User 2026-11-29: "sitzungen/sessions die tabelle/hostliste wird immer wieder auf original gesetzt auch wenn ich
    die spalten größe breite ändere, das nervt. wenn das manuell angepasst wird soll sowas nicht zurückgesetzt
    werden" - the Project column (the one that takes the rest) went back at the next read, a few seconds later."""
    from sandbox_ai_app import state
    from test_operator_window import running
    page = window.sandboxes
    window.show_page("sandboxes")
    for width in (1400, 700):  # (wide enough for all, and too narrow)
        window.resize(width, 800)
        qapp.processEvents()
        for n in range(3):
            running(window, f"web{n}", workspace=f"/srv/projects/a/long/path/{n}/" + "deeper/" * 5)
            page.instances[f"local:web{n}"].project = f"/srv/projects/a/long/path/{n}/" + "deeper/" * 5
        page.show_instances()
        qapp.processEvents()
        tree, header = page.table, page.table.header()
        assert header.sectionResizeMode(2) == QtWidgets.QHeaderView.ResizeMode.Interactive, "it can be dragged"
        monkeypatch.setattr(state, "dragging", lambda: True)
        header.resizeSection(2, 260 + width // 100)  # the human: Project
        header.resizeSection(1, 150 + width // 100)  # and Name
        monkeypatch.setattr(state, "dragging", lambda: False)
        wanted = [header.sectionSize(column) for column in (1, 2)]
        running(window, f"late{width}")  # the next read: a row more, then a state changed
        page.show_instances()
        qapp.processEvents()
        page.instances[f"local:late{width}"].state = "stopped"
        page.show_instances()
        window.resize(width + 120, 800)
        qapp.processEvents()
        assert [header.sectionSize(column) for column in (1, 2)] == wanted, width
        tree.user_columns, tree.user_sized = set(), False
