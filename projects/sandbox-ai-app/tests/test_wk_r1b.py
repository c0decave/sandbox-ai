"""Weekly bug-class review 2026-12-27, reviewer R1-B (GB classes x the app): B3 dead ends of the r9 slices 7-9, B19
pages that do not follow changes, B21 failures turned into an empty list.

Each test drives the real code path (offscreen Qt, sandbox-ai faked only where it would reach Podman or a host) and
fails on the base; the scans hold each pattern so that a new site of it fails too."""
import ast
import json
import re
import sys
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QApplication  # noqa: E402

from sandbox_ai_app import image_changes, preparing, prerequisites  # noqa: E402
from test_host_pages import env, sai  # noqa: E402,F401

APP = Path(__file__).resolve().parents[1] / "sandbox_ai_app"


# -- B19: a start's preparation chain (Build now on the Board, a fix plan's builds) is an image change --

def chain(sai, *commands, status=None):
    steps = [[f"step {number}", command] for number, command in enumerate(commands, 1)]
    argv = [sys.executable, "-I", "-c", prerequisites.CHAIN, json.dumps(steps)]
    return preparing.chain_status_argv(argv, status) if status else argv


def test_a_preparation_chain_that_builds_is_an_image_change_of_its_host(sai, tmp_path):
    """The Board's Build now and a start's fix plan run their builds as one chain (prerequisites.CHAIN, the steps as
    JSON): its end said nothing, and the Images page and the Board's image lists kept the images from before."""
    built = chain(sai, sai.command("build", "claude"), status=tmp_path / "status.json")
    assert image_changes.changes(built)
    assert image_changes.host_of(built) == "local"
    there = chain(sai, sai.command("hosts", "run", "lab", "--", "images", "pull", "postgres"))
    assert image_changes.changes(there) and image_changes.host_of(there) == "lab"
    assert not image_changes.changes(chain(sai, sai.command("secrets", "set", "KEY")))
    assert not image_changes.changes([sys.executable, "-I", "-c", "print(1)", "[not json"])


def test_the_chain_s_end_reads_the_pages_that_show_images_again(qapp, sai):
    said = []

    class Follower(QtWidgets.QWidget):
        def changed(self, host):
            said.append(host)
    follower = Follower()
    image_changes.follow(follower, follower.changed)
    try:
        assert image_changes.ended(chain(sai, sai.command("build", "--variant", "gpu")), 1)
        QApplication.processEvents()
        assert said == ["local"]
    finally:
        follower.deleteLater()
        QApplication.processEvents()


def test_scan_a_chain_run_without_a_terminal_says_its_end_to_the_images():
    """The pattern: a function that runs a chain_argv itself (subprocess, no terminal tab) - the three places a command
    of the app ends never see it, so the function says its end (image_changes.ended)."""
    for path in sorted(APP.glob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            text = ast.unparse(node)
            if "chain_argv(" in text and re.search(r"subprocess\.(run|Popen)\(", text):
                assert "image_changes.ended(" in text, f"{path.name}: {node.name}"


# -- B3: the preset's Fill in form never shows a command line to copy --

def form_texts(form):
    from PySide6.QtWidgets import QLabel
    return [label.text() for label in form.findChildren(QLabel)]


@pytest.mark.parametrize("preset", ["binary-analysis", "remote-llm", "local-llm", "browser"])
def test_the_fill_in_form_shows_no_sandbox_ai_command_to_type(qapp, sai, preset):
    """The form under each field said "sandbox-ai llm add gpu --kind vllm --url …", "sandbox-ai vpn add ts
    --tailscale", "e.g. sandbox-ai mcp add hub:binwalk": lines to copy into a terminal beside the form's own buttons
    (New VPN profile…, Add a server…) - and for an MCP server the start adds a catalog entry itself (asked first)."""
    from sandbox_ai_app import presets as PR
    from sandbox_ai_app.preset_gallery import PlaceholderForm
    form = PlaceholderForm(sai, PR.find(preset))
    try:
        said = [text for text in form_texts(form) if re.search(r"\bsandbox-ai [a-z]", text)]
        assert not said, said
        if preset == "binary-analysis":  # (the catalog entry named: what to type, the start adds it)
            assert form.fields["<mcp:unpack>"].lineEdit().placeholderText() == "hub:binwalk"
            assert form.fields["<mcp:scan>"].lineEdit().placeholderText() == "hub:yara"
    finally:
        form.deleteLater()
        QApplication.processEvents()


def test_scan_every_command_hint_of_a_preset_has_its_way_in_the_form():
    """Every hint of a built-in preset that names a sandbox-ai command is one the form does itself: its kind has a
    button there (vpn, llm on this machine), or the start provides it (mcp: a catalog entry; a variant: built)."""
    from sandbox_ai_app import presets as PR
    done_by = {"vpn": "New VPN profile…", "llm": "Add a server…", "mcp": "start", "text": "start"}
    for preset in PR.PRESETS:
        for placeholder in preset.placeholders:
            if re.search(r"\bsandbox-ai [a-z]", str(placeholder.hint)):
                assert placeholder.kind in done_by, (preset.id, placeholder.marker, placeholder.hint)


# -- B21: a read that failed is said, never an empty list that looks like "none" --

def test_the_credentials_page_says_when_this_machine_s_git_logins_could_not_be_read(qapp, wait, monkeypatch):
    """Git logins and Publish logins of this machine: a failed read left both tabs empty ("an older sandbox-ai") and
    said nothing - as if there were none."""
    from sandbox_ai_app import widgets
    from test_credentials_page import FakeSai
    from sandbox_ai_app.credentials_page import CredentialsPage
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    sai = FakeSai()

    def broken():
        raise ValueError("git-logins.json: not a list of logins")
    sai.git_logins = broken
    page = CredentialsPage(sai, lambda *a, **k: None)
    try:
        page.refresh()
        assert wait(lambda: not widgets.busy(page) and page.secrets.rowCount() == 2)
        assert "git-logins.json: not a list of logins" in page.message.text()
    finally:
        page.deleteLater()
        QApplication.processEvents()


@pytest.mark.parametrize("which", ["activity", "traffic"])
def test_the_source_pickers_say_when_the_running_starts_could_not_be_read(qapp, which):
    """Activity and Traffic: runs() or sessions() failed - the picker just lacked every running start, unsaid."""
    from test_activity_sources import FakeSai, row
    sai = FakeSai(sessions=[row("old", "stopped")])

    def broken():
        raise OSError("registry.json: Permission denied")
    sai.runs = broken
    if which == "activity":
        from sandbox_ai_app import activity_page
        page = activity_page.ActivityPage(sai)
        page.restart = lambda: None
        page.local_listed(page.listing_token, None, page.read_sources(), None)
    else:
        from sandbox_ai_app import traffic_page
        page = traffic_page.TrafficPage(sai)
        page.restart = lambda: None
        page.listed(page.sources_token, None, page.read_sources(), None)
    try:
        assert "The running starts could not be read: registry.json: Permission denied" in page.status.text()
    finally:
        getattr(page, "shutdown", lambda: None)()
        page.deleteLater()
        QApplication.processEvents()


def test_the_prompts_page_says_an_answer_it_could_not_read(qapp, monkeypatch):
    from sandbox_ai_app import backend, prompts_page, widgets
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page = prompts_page.PromptsPage(backend.SandboxAI())
    try:
        page.listed((0, "[{\"id\": \"a\", \"name\": \"A\"}]", ""), None, page.token)
        assert page.list.rowCount() == 1
        page.listed((0, "Traceback (most recent call last):", ""), None, page.token)
        assert page.list.rowCount() == 0 and "The prompts could not be read" in page.message.text()
    finally:
        page.deleteLater()
        QApplication.processEvents()


# What a read of a page may still turn into its default when it fails without a word in the handler itself - each
# looked at in this review: the page says it elsewhere, or it is a part the page does not depend on (an offer while
# typing, a value typed in then, a menu of a few extras). A new site fails the scan; a site that goes is taken out.
HELD = {
    "activity_page.py:read_sources": 1,  # the runs of the Canaries tab: an older sandbox-ai has none
    "board_view_01_frame.py:read_forbidden": 1,  # shown on the System page
    "board_view_01_frame.py:read_policy": 1,  # the launcher's check of the board judges the start itself
    "board_view_03_images.py:load_user_images": 2,  # the variants' bases and templates: the images' own read says
    "board_view_03_images.py:read": 2,  # (the same read, its inner function)
    "credentials_page.py:fill_cloud_menu": 1,  # a menu of cloud logins: not loadable, not offered
    "credentials_page.py:read": 1,  # the other hosts of the secret's chooser: this machine's only
    "credentials_page.py:refresh": 1,  # (the same, its outer function)
    "identities_page.py:read": 1,  # only an offer while typing
    "identities_page.py:refresh": 1,
    "prerequisites.py:read": 1,  # the launcher's plan refuses what the page could not look at
    "service_live_view.py:ready_offered": 1,  # the ready services of Add a service: Other… (any spec) still is
    "team_build.py:read": 3,  # not answered: the restart says what is wrong itself
    "ui_sessions_live.py:read": 2,  # the MCP servers / the plan of Resume with…: typed in then, "On the Board…" says
    "usage_read.py:read": 1,  # the servers' hints beside the bars: the bars do not depend on them
}


def test_scan_a_failed_read_is_said_not_turned_into_an_empty_list():
    """B21's pattern on the app's pages: `except Exception` in a read (read*, refresh*, load*, list*, fill*, fetch*)
    whose handler sets or returns an empty default and says nothing - the list then looks like "none"."""
    READS = re.compile(r"^(read|refresh|load|list|fill|fetch)")
    SAYS = ("warn(", "inform(", "setText(", "notice", "raise", "show_", "say(", "failed(", "problems.append",
            "error=")

    def empty(value):
        return (isinstance(value, (ast.List, ast.Dict, ast.Tuple)) and
                not (getattr(value, "elts", None) or getattr(value, "keys", None))) or \
            (isinstance(value, ast.Constant) and value.value in (None, ""))
    found = {}
    for path in sorted(APP.glob("*.py")):
        if path.name.startswith(("backend", "remote", "files.py", "state.py", "applog", "crashguard")):
            continue
        for function in ast.walk(ast.parse(path.read_text())):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) or not READS.match(function.name):
                continue
            for node in ast.walk(function):
                if not isinstance(node, ast.ExceptHandler) or node.type is None or \
                        "Exception" not in ast.unparse(node.type) or any(w in ast.unparse(node) for w in SAYS):
                    continue
                if any(isinstance(st, ast.Assign) and empty(st.value) or isinstance(st, ast.Return) and
                       (st.value is None or empty(st.value)) for st in node.body):
                    key = f"{path.name}:{function.name}"
                    found[key] = found.get(key, 0) + 1
    assert {k: v for k, v in found.items() if v > HELD.get(k, 0)} == {}, "a new failed read turned into a default"
    assert {k: v for k, v in HELD.items() if found.get(k, 0) < v} == {}, "fewer now: take them out of HELD"


# -- B3: no text of the app's pages says a command to type or a page to go to where a button does it --

def test_an_ended_terminal_tab_has_why_in_its_menu(qapp, monkeypatch):
    """The tab's last line said "More: sandbox-ai why NAME" - a command to type into another terminal; now it says
    "right-click › Why…" and the tab's menu has Why…, asked on the start's host."""
    from sandbox_ai_app import terminal, why_view
    shown = []
    monkeypatch.setattr(why_view, "show_why", lambda parent, sai, host, name, owner=None: shown.append((host, name)))

    class View:
        start_host, start_name, tab_title, exit_status = "lab", "q1", "attach q1", 1

        class bridge:  # noqa: N801
            @staticmethod
            def _send(data):
                pass

    class Tabs:
        def indexOf(self, view):  # noqa: N802
            return -1
    page = type("Page", (), {"tabs": Tabs(), "sai": object(), "why_entry": terminal.TerminalsPage.why_entry})()
    view = View()
    assert page.why_entry(view) == []
    terminal.TerminalsPage.ended_why(page, view, {"ended_by": "oom", "words": "x", "evidence": "OOM"}, None, "lab")
    (text, enabled, why, run), = page.why_entry(view)
    assert (text, enabled, why) == ("Why…", True, None)
    run()
    assert shown == [("lab", "q1")]


POINTERS = (
    r"\bMore: sandbox-ai\b", r"\bsee sandbox-ai [a-z]", r"\blook at it \(`sandbox-ai",
    r"sandbox-ai [a-z][\w -]* (?:lists|shows) what", r"Refresh shows\b", r"sandbox-ai bridge revoke \{id\} closes",
    r"\blook at the [A-Z][a-z]+ page\b", r"\(sandbox-ai llm check \{name\}\)", r"or: sandbox-ai llm check",
    r"sandbox-ai build ssh\.", r"is in sandbox-ai logs and sandbox-ai mcp show",
    r"keep it in \{folder\}", r"look at the Images page",
)


def test_scan_no_page_text_points_at_a_command_where_the_app_does_it():
    """The pointer patterns fixed in this review: a new text of a page (tr/N_, not the Help area) with one of them
    fails. Help and tooltips that name the command a button runs stay (they describe, they do not send away)."""
    found = []
    for path in sorted(APP.glob("*.py")):
        if path.name.startswith(("help_", "tours", "guide")):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("tr", "N_") \
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                text = node.args[0].value
                found += [f"{path.name}:{node.lineno}: {text[:90]}" for pattern in POINTERS if re.search(pattern, text)]
    assert found == []


def test_the_backend_says_no_command_to_type_for_a_secret_it_could_not_remove():
    text = (APP / "backend_01_core.py").read_text()
    assert "; sandbox-ai secrets delete {name})" not in text and "Credentials › Secrets removes it" in text


# -- B3: a sandbox-ai preset file dropped on the Board is kept among sandbox-ai's presets (it said "keep it in
# ~/.config/sandbox-ai/presets/") --

@pytest.fixture
def isolated(tmp_path, monkeypatch):
    from sandbox_ai_app import widgets
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    return tmp_path


def test_a_dropped_sandbox_ai_preset_is_kept_among_its_presets(qapp, isolated, monkeypatch):
    from PySide6.QtCore import QPointF
    from sandbox_ai_app import backend, widgets
    from sandbox_ai_app.board_view import BoardPage
    page = BoardPage(backend.SandboxAI(), lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        dropped = isolated / "downloads"
        dropped.mkdir()
        preset = dropped / "my-lab.json"
        preset.write_text(json.dumps({"format": "sandbox-ai preset", "name": "my-lab", "arguments": ["--offline"]}))
        menus = []
        answer = [None]
        monkeypatch.setattr(page, "choose_drop", lambda choices, point=None: menus.append(choices) or answer[0])
        assert page.drop_paths([str(preset)], QPointF(0, 0)) is None, "a closed menu keeps nothing"
        assert menus == [[("sandbox-ai-preset", "Keep it among sandbox-ai's presets")]]
        folder = isolated / "config" / "sandbox-ai" / "presets"
        assert not folder.exists()
        answer[0] = "sandbox-ai-preset"
        assert page.drop_paths([str(preset)], QPointF(0, 0)) == "sandbox-ai-preset"
        assert (folder / "my-lab.json").read_text() == preset.read_text()
        from sandbox_ai_app import short_notices as SN
        assert widgets.SHOWN == [] and "my-lab.json is kept among sandbox-ai's presets" in SN.SHOWN[-1][1]
        assert page.drop_paths([str(preset)], QPointF(0, 0)) == "sandbox-ai-preset"
        assert sorted(p.name for p in folder.iterdir()) == ["my-lab.json"], "the same preset is not kept twice"
        preset.write_text(json.dumps({"format": "sandbox-ai preset", "name": "my-lab", "arguments": []}))
        assert page.drop_paths([str(preset)], QPointF(0, 0)) == "sandbox-ai-preset"
        assert sorted(p.name for p in folder.iterdir()) == ["my-lab-2.json", "my-lab.json"], "never over another"
    finally:
        page.deleteLater()


# -- B19: a field greyed before it had a parent (a form's row made, then added) runs its fix on a click --

def test_a_field_greyed_before_it_had_a_parent_runs_its_fix(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QComboBox, QVBoxLayout, QWidget
    from sandbox_ai_app import widgets
    ran = []
    combo = QComboBox()
    widgets.set_enabled(combo, False, "No LLM server has models yet.", fix=lambda: ran.append(1))
    holder = QWidget()
    QVBoxLayout(holder).addWidget(combo)
    holder.resize(300, 100)
    holder.show()
    try:
        for _ in range(3):
            QApplication.processEvents()
        QTest.mouseClick(holder, Qt.MouseButton.LeftButton, pos=combo.geometry().center())
        for _ in range(3):
            QApplication.processEvents()
        assert ran == [1]
        other = QWidget()
        QVBoxLayout(other).addWidget(combo)
        other.resize(300, 100)
        other.show()
        for _ in range(3):
            QApplication.processEvents()
        QTest.mouseClick(other, Qt.MouseButton.LeftButton, pos=combo.geometry().center())
        for _ in range(3):
            QApplication.processEvents()
        assert ran == [1, 1], "moved to another form: the click there runs it"
        other.close()
    finally:
        holder.close()


# -- B3: mcp logs on a sandbox-ai without it offers the update (it said "(update it); sandbox-ai mcp show NAME") --

def test_mcp_logs_on_an_older_sandbox_ai_offers_its_update(isolated, monkeypatch):
    from sandbox_ai_app import backend
    sai = backend.SandboxAI()
    usage = ("usage: sandbox-ai mcp [-h] {list,start,stop} ...\nsandbox-ai mcp: error: argument command: "
             "invalid choice: 'logs' (choose from 'list', 'start', 'stop')")
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=120, input=None: (2, "", usage))
    for host in ("ct1", "local"):
        with pytest.raises(ValueError) as refused:
            sai.host_mcp_logs(host, "web")
        assert backend.too_old_said(str(refused.value)) is not None, host
        assert "sandbox-ai mcp show" not in str(refused.value)


# -- B3: "Login from: the central login" with none stored offers Log in… (its tip said "sandbox-ai login AGENT
# (Credentials page, Agent logins) keeps one") --

def test_choosing_a_central_login_none_keeps_offers_log_in(qapp, isolated, monkeypatch):
    import time
    from sandbox_ai_app import backend, go_to
    from sandbox_ai_app.board_view import BoardPage
    offered = []
    monkeypatch.setattr(go_to, "said", lambda parent, title, text, words, page, action=None, host=None, tab=None,
                        args=(), warning=True: offered.append((text, words, page, action, host, tab, args)))
    page = BoardPage(backend.SandboxAI(), lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        page.session_login_data["local"] = {"central": {}, "sessions": []}
        page.session_login_when["local"] = time.monotonic()
        home = page.board.first("home") or page.board.add("home")
        page.inspect(page.board.node(home.id))
        combo = page.login_combo
        assert combo.model().item(combo.findData("central")).isEnabled()
        assert "choosing it offers Log in…" in combo.model().item(combo.findData("central")).toolTip()
        before = combo.currentData()
        combo.setCurrentIndex(combo.findData("central"))
        assert combo.currentData() == before, "the choice goes back at once"
        qapp.processEvents()
        (text, words, target, action, host, tab, args), = offered
        assert (words, target, action, host, tab, args) == ("Log in…", "credentials", "login", "local", "logins",
                                                            (False, "claude"))
        assert "No central claude login is stored on this computer yet" in text
        assert page.board.node(home.id).props == {}, "nothing chosen on the board"
    finally:
        page.check_timer.stop()
        page.deleteLater()


def test_the_credentials_login_takes_the_agent_it_is_given(monkeypatch):
    from sandbox_ai_app import credentials_page
    ran = []
    page = type("Page", (), {})()
    page.logins, page.host = None, (lambda: "local")
    page.sai = type("Sai", (), {"agents": ["claude", "codex"], "command": lambda self, *a: ["sandbox-ai", *a]})()
    page.terminal = lambda argv, title: ran.append(argv)
    monkeypatch.setattr(credentials_page, "selected", lambda table: None)
    credentials_page.CredentialsPage.login(page, False, "codex")
    assert ran == [["sandbox-ai", "login", "codex"]]


def test_team_check_on_an_older_sandbox_ai_says_it_as_an_update_offer(isolated, monkeypatch):
    from sandbox_ai_app import backend
    sai = backend.SandboxAI()
    usage = "usage: sandbox-ai team start [-h] ...\nsandbox-ai: error: unrecognized arguments: --dry-run --json"
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=120, input=None: (2, "", usage))
    for host in ("ct1", "local"):
        found = sai.team_check(host, "t1", ["claude", "codex"], "/work")
        assert found["code"] == "too-old" and backend.too_old_said(found["error"]) is not None, (host, found)
        assert "sandbox-ai hosts update" not in found["error"]
