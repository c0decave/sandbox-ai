"""Open a file in the session's browser and in the system browser (the Files page's menu of a file; user request
2026-12-14, "in dateimanager option bei file fuer open mit browser (session) open mit systembrowser"). Backend: the
running sessions of this machine with their workspaces and browsers (backend.browser_targets), `sandbox-ai browser open
START PATH --json` (backend.browser_open). Page: the two entries of the menu - enabled for a file of a running
session's workspace on this machine (a chooser when several sessions hold the folder; an offer to start the browser first,
asked), the system browser for a file of this machine, a copy for the agent's folders and remote systems, a warning for
HTML - offscreen, with sandbox-ai's command stood in for by a recorder."""
import json
import os
from types import SimpleNamespace


import pytest

from sandbox_ai_app import backend
from test_backend import fake_run, sai  # noqa: F401


def record_of(tmp_path, name, workspace, session=None, extra=None):
    """A registered run (fake_run) with the fields the app reads - the session's name, its workspaces as run.json has them."""
    directory = fake_run(tmp_path, name=name, workspace=workspace, session=session)
    data = json.loads((directory / "run.json").read_text())
    data.update({"kind": "agent", "directory": str(directory), "start": session,
                 "workspace_checks": {"workspaces": [{"host": str(workspace), "sandbox": "/work", "mode": "rw"}]},
                 **(extra or {})})
    (directory / "run.json").write_text(json.dumps(data))
    return directory


def make_session(tmp_path, name):
    folder = tmp_path / "state" / "sandbox-ai" / "sessions" / name
    (folder / "home").mkdir(parents=True)
    (folder / "session.json").write_text(json.dumps({
        "agent": "claude", "backend": "podman", "cwd": str(tmp_path), "created": "2026-11-03T10:00:00Z",
        "options": [], "workspace": str(tmp_path / name)}))


def test_the_running_sessions_with_their_workspaces_and_browsers(sai, tmp_path):  # noqa: F811
    for name in ("web", "api", "old", "bare", "first"):
        make_session(tmp_path, name)
        (tmp_path / name).mkdir()
    record_of(tmp_path, "r-first", tmp_path / "first", "first", {"browser": {
        "kind": "chromium", "control": "human", "workspaces": ["/work"], "workspaces_why": None}})
    record_of(tmp_path, "r-web", tmp_path / "web", "web", {"browser": {
        "kind": "chromium", "control": "human", "workspaces": ["/work"], "workspaces_why": None,
        "workspace_mounts": [{"host": str(tmp_path / "web"), "sandbox": "/work"}]},
        "components_live": ["browser"]})
    record_of(tmp_path, "r-api", tmp_path / "api", "api", {"components_live": ["browser"]})  # (no browser yet)
    record_of(tmp_path, "r-old", tmp_path / "old", "old", {"browser": {"kind": "firefox", "control": "human"}})
    record_of(tmp_path, "r-bare", tmp_path / "bare", "bare", {"browser": {
        "kind": "chromium", "control": "both", "workspaces": [], "workspace_mounts": [],
        "workspaces_why": "--hide ..."}})
    found = {target["start"]: target for target in sai.browser_targets()}
    assert sorted(found) == ["api", "bare", "first", "old", "web"]
    web = found["web"]
    assert web["workspaces"] == [(os.path.realpath(tmp_path / "web"), "/work")]
    assert web["browser"] == {"kind": "chromium", "control": "human", "files": True}
    assert found["api"]["browser"] is None and found["api"]["can_start"] is True
    assert found["old"]["browser"]["files"] is None, "an older browser: it has no workspace"
    # (the first build recorded the sandbox paths only: nothing says that its mount is the run's folder - restarted)
    assert found["first"]["browser"]["files"] is None, "the first build's record: no host folder of the mount"
    assert found["bare"]["browser"]["files"] is False and "--hide" in found["bare"]["browser"]["why"]


def test_a_paused_a_stopped_and_a_remote_podman_run_is_no_target(sai, tmp_path):  # noqa: F811
    for name in ("paused", "remote", "bwrap", "plain"):
        make_session(tmp_path, name)
        (tmp_path / name).mkdir()
    paused = record_of(tmp_path, "r-paused", tmp_path / "paused", "paused", {"browser": {"kind": "chromium"}})
    (paused / "paused").write_text("")
    record_of(tmp_path, "r-remote", tmp_path / "remote", "remote", {"podman_url": "ssh://elsewhere"})
    record_of(tmp_path, "r-bwrap", tmp_path / "bwrap", "bwrap", {"backend": "bwrap"})
    record_of(tmp_path, "r-plain", tmp_path / "plain", "plain", {})
    assert [target["start"] for target in sai.browser_targets()] == ["plain"]


def test_browser_open_asks_the_command_line_for_json_and_gives_it_the_path_after_two_dashes(sai, monkeypatch):  # noqa: F811
    calls = []
    monkeypatch.setattr(sai, "agents_json", lambda host, args, timeout=600: calls.append((host, args)) or {
        "ok": True, "message": "web: opening /work/a.html in its Chromium", "notes": []})
    assert sai.browser_open("local", "web", "/home/me/proj/-a.html")["ok"]
    assert calls == [("local", ["browser", "open", "--json", "--", "web", "/home/me/proj/-a.html"])]
    for start, path in (("", "/x"), ("web;x", "/x"), ("web", ""), ("web", "x\0y"), ("web", "a\nb"), ("web", 3)):
        with pytest.raises(ValueError):
            sai.browser_open("local", start, path)
    assert len(calls) == 1


# -- the page --

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import files_page, widgets  # noqa: E402

from test_files_page import select, settle, setup  # noqa: E402,F401
from test_live_mcp_ui import at_once  # noqa: E402

SESSION_BROWSER = "Open in the session's browser"
SYSTEM_BROWSER = "Open in the system browser"


def target(ws, start="web", browser="present", can_start=False, extra=None):
    have = {"kind": "chromium", "control": "human", "files": True} if browser == "present" else browser
    return {"start": start, "run": f"r-{start}", "workspaces": [(str(ws), "/work")], "browser": have,
            "can_start": can_start, **(extra or {})}


def actions_of(page, pane):
    return {action.text(): action for action in page.menu(pane).actions() if action.text()}


@pytest.fixture
def stood_in(setup, monkeypatch):
    """The page with sandbox-ai's commands stood in for (what they were asked is in CALLS, answers in ANSWERS),
    background run on this thread, the system's opener recorded."""
    page, ws, host, outside = setup
    real = files_page.background

    monkeypatch.setattr(files_page, "background", lambda function, *args, **kw: at_once(
        function, *args, done=kw["done"]) if str(kw.get("what", "")).startswith("browser ") else real(
        function, *args, **kw))
    calls, answers, opened = [], {}, []

    def command(name):
        def run(*args):
            calls.append((name, *args))
            answer = answers.get(name, {"ok": True, "message": f"{name} done", "notes": []})
            if isinstance(answer, Exception):
                raise answer
            return answer
        return run
    for name in ("browser_open", "browser_start", "browser_stop"):
        setattr(page.sai, name, command(name))
    page.sai.browser_targets = lambda: []
    monkeypatch.setattr(files_page, "system_open", lambda url: opened.append(url.toEncoded().data().decode()) or True)
    return SimpleNamespace(page=page, ws=ws, host=host, outside=outside, calls=calls, answers=answers, opened=opened)


def test_the_menu_offers_both_for_a_file_of_a_running_sessions_workspace(stood_in):
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws)]
    select(page.left, "a.txt")
    found = actions_of(page, page.left)
    assert found[SESSION_BROWSER].isEnabled() and found[SYSTEM_BROWSER].isEnabled()
    assert "read-only" in found[SESSION_BROWSER].toolTip() and "outside the sandbox" in found[SYSTEM_BROWSER].toolTip()
    names = [action.text() for action in page.menu(page.left).actions()]
    assert names.index(SESSION_BROWSER) == names.index("View as Markdown") + 1, "beside the other ways to open it"


@pytest.mark.parametrize("pick, session, system", [
    ("sub", "Choose one file", "Choose one file"),                 # a folder
    ("escape", "Choose one file", "Choose one file"),              # a link: never followed
])
def test_a_folder_and_a_link_open_in_no_browser(stood_in, pick, session, system):
    page = stood_in.page
    page.browser_targets = [target(stood_in.ws)]
    select(page.left, pick)
    found = actions_of(page, page.left)
    assert not found[SESSION_BROWSER].isEnabled() and session in found[SESSION_BROWSER].toolTip()
    assert not found[SYSTEM_BROWSER].isEnabled() and system in found[SYSTEM_BROWSER].toolTip()


def test_a_file_outside_every_running_sessions_workspace_has_the_system_browser_only(stood_in):
    page, host = stood_in.page, stood_in.host
    page.browser_targets = [target(stood_in.ws)]
    (host / "h.html").write_text("<p>h</p>")
    page.right.list()
    select(page.right, "h.html")
    found = actions_of(page, page.right)
    assert not found[SESSION_BROWSER].isEnabled()
    assert "workspace of a running session" in found[SESSION_BROWSER].toolTip()
    assert found[SYSTEM_BROWSER].isEnabled()
    page.browser_targets = []  # no session runs
    found = actions_of(page, page.left)
    select(page.left, "a.txt")
    found = actions_of(page, page.left)
    assert not found[SESSION_BROWSER].isEnabled() and found[SYSTEM_BROWSER].isEnabled()


def test_the_host_pane_in_a_workspace_is_a_file_of_the_session_too(stood_in):
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws)]
    page.right.go_path(str(ws / "sub"))
    settle(page.right)
    select(page.right, "b.txt")
    options, why = page.session_browser_options(page.right, page.right.by_name["b.txt"])
    assert why is None and [(o["start"], o["sandbox_path"]) for o in options] == [("web", "/work/sub/b.txt")]


def test_a_remote_systems_file_is_in_no_sessions_workspace(stood_in, monkeypatch):
    page = stood_in.page
    page.browser_targets = [target(stood_in.ws)]
    select(page.left, "a.txt")
    monkeypatch.setattr(page.left, "remote", lambda: True)
    options, why = page.session_browser_options(page.left, page.left.by_name["a.txt"])
    assert options == [] and "only for a file of this computer" in why.lower()


def test_one_session_opens_the_file_by_its_path_on_this_machine(stood_in):
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws)]
    stood_in.answers["browser_open"] = {"ok": True, "message": "web: opening /work/a.txt in its Chromium (the app's "
                                        "Browser button shows it)", "notes": ["a note"]}
    select(page.left, "a.txt")
    actions_of(page, page.left)[SESSION_BROWSER].trigger()
    assert stood_in.calls == [("browser_open", "local", "web", str(ws / "a.txt"))]
    assert "opening /work/a.txt in its Chromium" in page.message.text() and "a note" in page.message.text()


def test_several_sessions_ask_which(stood_in, monkeypatch):
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws, "web"), target(ws, "api")]
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "api", raising=False)
    select(page.left, "a.txt")
    actions_of(page, page.left)[SESSION_BROWSER].trigger()
    assert stood_in.calls == [("browser_open", "local", "api", str(ws / "a.txt"))]
    assert any("Several running sessions" in text for _, text, _ in widgets.SHOWN)


def test_a_session_without_a_browser_is_offered_one_first(stood_in):
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws, browser=None, can_start=True)]
    stood_in.answers["browser_start"] = {"ok": True, "kind": "chromium", "control": "human", "message": "started"}
    select(page.left, "a.txt")
    actions_of(page, page.left)[SESSION_BROWSER].trigger()
    assert [call[0] for call in stood_in.calls] == ["browser_start", "browser_open"]
    assert stood_in.calls[0][1:] == ("local", "web", None, None)
    assert any("has no browser yet" in text for _, text, _ in widgets.SHOWN), "asked first"


def test_a_session_that_cannot_take_a_browser_says_so(stood_in):
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws, browser=None, can_start=False)]
    select(page.left, "a.txt")
    actions_of(page, page.left)[SESSION_BROWSER].trigger()
    assert stood_in.calls == []


def test_a_browser_that_ended_meanwhile_is_offered_again(stood_in):
    from sandbox_ai_app import backend
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws)]
    stood_in.answers["browser_open"] = backend.AgentsRefused("web has no browser now: sandbox-ai browser start web",
                                                             "no-browser", {})
    select(page.left, "a.txt")
    actions_of(page, page.left)[SESSION_BROWSER].trigger()
    assert [call[0] for call in stood_in.calls][:2] == ["browser_open", "browser_start"]


def test_a_browser_of_an_older_version_is_restarted_when_the_human_says_so(stood_in):
    from sandbox_ai_app import backend
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws, browser={"kind": "firefox", "control": "agent", "files": None})]
    refusal = backend.AgentsRefused("web: its browser was started by an older sandbox-ai, which mounts no workspace "
                                    "into it. Stop it and start it again: sandbox-ai browser stop web, then sandbox-ai "
                                    "browser start web", "restart-browser", {})
    answers = [refusal, {"ok": True, "message": "opened", "notes": []}]
    page.sai.browser_open = lambda *args: stood_in.calls.append(("browser_open", *args)) or (
        lambda a: (_ for _ in ()).throw(a) if isinstance(a, Exception) else a)(answers.pop(0))
    stood_in.answers["browser_start"] = {"ok": True, "kind": "firefox", "control": "agent", "message": "started"}
    select(page.left, "a.txt")
    actions_of(page, page.left)[SESSION_BROWSER].trigger()
    assert [call[0] for call in stood_in.calls] == ["browser_open", "browser_stop", "browser_start", "browser_open"]
    assert stood_in.calls[2][1:] == ("local", "web", "firefox", "agent"), "as it was: its kind and who drives it"
    assert any("older sandbox-ai" in text for _, text, _ in widgets.SHOWN), "the refusal's own words are in the question"


def test_a_refusal_is_shown_in_its_own_words(stood_in):
    from sandbox_ai_app import backend
    page, ws = stood_in.page, stood_in.ws
    page.browser_targets = [target(ws)]
    stood_in.answers["browser_open"] = backend.AgentsRefused("web: its browser has no workspace mounted (--hide ...)",
                                                             "no-workspace", {})
    select(page.left, "a.txt")
    actions_of(page, page.left)[SESSION_BROWSER].trigger()
    assert "no workspace mounted" in page.message.text()
    assert any("no workspace mounted" in text for _, text, _ in widgets.SHOWN)


# -- the system browser --

def test_a_file_of_this_machine_opens_by_its_path_and_a_page_warns(stood_in):
    page, host = stood_in.page, stood_in.host
    (host / "p q.html").write_text("<p>x</p>")
    (host / "n.txt").write_text("x")
    page.right.list()
    select(page.right, "p q.html")
    actions_of(page, page.right)[SYSTEM_BROWSER].trigger()
    assert stood_in.opened == [f"file://{host}/p%20q.html"]
    assert "outside the sandbox" in page.message.text() and "profile" in page.message.text()
    select(page.right, "n.txt")
    actions_of(page, page.right)[SYSTEM_BROWSER].trigger()
    assert stood_in.opened[-1] == f"file://{host}/n.txt"
    assert "outside the sandbox" not in page.message.text() and "opened with your system's program" in page.message.text()


def test_the_name_of_a_file_is_never_a_shell_word(stood_in):
    """No shell: the URL names the file as it is (the name's own bytes, percent-encoded), whatever it holds."""
    page, host = stood_in.page, stood_in.host
    odd = "a;b$(x) `y` 'q' & z.html"
    (host / odd).write_text("x")
    page.right.list()
    select(page.right, odd)
    actions_of(page, page.right)[SYSTEM_BROWSER].trigger()
    assert len(stood_in.opened) == 1
    from urllib.parse import unquote
    assert unquote(stood_in.opened[0]) == f"file://{host}/{odd}"


def test_a_file_of_an_agents_folder_goes_as_a_copy(stood_in):
    """The agent could turn its file into a link before the browser reads it: a copy in the app's own folder opens."""
    page, ws = stood_in.page, stood_in.ws
    (ws / "page.html").write_text("<p>agent</p>")
    page.left.list()
    select(page.left, "page.html")
    actions_of(page, page.left)[SYSTEM_BROWSER].trigger()
    from conftest import wait_until
    from PySide6.QtWidgets import QApplication
    assert wait_until(QApplication.instance(), lambda: bool(stood_in.opened), 10)
    opened = stood_in.opened[0]
    assert opened.startswith("file://") and str(ws) not in opened
    from urllib.parse import unquote
    copy = unquote(opened[len("file://"):])
    assert os.path.basename(copy) == "page.html" and open(copy).read() == "<p>agent</p>"
    assert "A copy" in page.message.text() and "outside the sandbox" in page.message.text()


def test_a_remote_file_is_copied_first(stood_in, tmp_path):
    """copy_for_system_browser: a plain file of a root, as a copy in the app's own folder (the SFTP root's copy_entry is
    the Files page's own transfer; here a local root stands in for it)."""
    from sandbox_ai_app import files
    (tmp_path / "far").mkdir()
    (tmp_path / "far" / "r.html").write_text("<p>far</p>")
    (tmp_path / "far" / "big").write_bytes(b"x" * 10)
    copy = files_page.FilesPage.copy_for_system_browser(files.Root(str(tmp_path / "far"), sandbox=True), "r.html", "r.html")
    assert copy and open(copy).read() == "<p>far</p>" and os.path.dirname(copy) != str(tmp_path / "far")
    assert oct(os.stat(copy).st_mode & 0o111) == "0o0", "nothing made executable"
    (tmp_path / "far" / "dir").mkdir()
    assert files_page.FilesPage.copy_for_system_browser(files.Root(str(tmp_path / "far"), sandbox=True), "dir", "dir") is None


def test_a_remote_file_larger_than_the_limit_is_copied_after_a_question(stood_in, monkeypatch):
    """Weekly review R3-B (B11): a remote file over EXPORT_LIMIT (32 MiB: a video, a PDF) was not offered at all
    ("this one is larger than 32 MiB"). The human decides: asked once, copied whole to the private folder, opened."""
    from conftest import wait_until
    from PySide6.QtWidgets import QApplication
    page = stood_in.page
    select(page.left, "a.txt")
    monkeypatch.setattr(page.left, "remote", lambda: True)
    entry = page.left.by_name["a.txt"]
    monkeypatch.setattr(files_page, "EXPORT_LIMIT", 2)
    assert page.system_browser_why(page.left, entry) is None
    widgets.SHOWN.clear()
    page.open_in_system_browser(page.left, entry)
    assert [title for title, *_ in widgets.SHOWN] == ["Copy a large file first?"]
    assert wait_until(QApplication.instance(), lambda: bool(stood_in.opened), 10), page.message.text()
    from urllib.parse import unquote
    copy = unquote(stood_in.opened[0][len("file://"):])
    assert open(copy).read() == "alpha" and str(stood_in.ws) not in copy
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # (No: nothing is copied)
    stood_in.opened.clear()
    assert page.open_in_system_browser(page.left, entry) is None and stood_in.opened == []


def test_the_targets_are_read_with_the_paths_in_the_background(setup, monkeypatch):
    page, ws, host, _ = setup
    real = files_page.background
    monkeypatch.setattr(files_page, "background", lambda function, *args, **kw: at_once(function, *args, done=kw["done"])
                        if function is page.sai.browser_targets else real(function, *args, **kw))
    page.sai.browser_targets = lambda: [target(ws)]
    page.browser_targets_at = None
    page.read_sandbox_paths()
    assert page.browser_targets == [target(ws)] and page.browser_targets_at is not None
    page.sai.browser_targets = lambda: (_ for _ in ()).throw(OSError("registry unreadable"))
    page.read_browser_targets()
    assert page.browser_targets == [target(ws)], "what was read stays when a read fails"


# -- the system browser hands over what a browser renders, and a plain file, only --

@pytest.mark.parametrize("name", ["tool.command", "x.terminal", "a.jar", "a.pkg", "a.dmg", "run.sh", "a.py", "x.app",
                                  "a.desktop", "a.scpt", "a.workflow", "a.exe", "a.bat", "a.webloc", "a.html.command",
                                  "noextension", "a.HTML.sh"])
def test_what_a_browser_does_not_render_is_not_offered_to_the_system(stood_in, name):
    """macOS runs .command and .terminal in Terminal and opens .jar, .pkg, .dmg: the system's default program for
    them is no browser - the entry is disabled with the why, and nothing reaches the system."""
    page, host = stood_in.page, stood_in.host
    (host / name).write_text("#!/bin/sh\necho hi\n")
    page.right.list()
    select(page.right, name)
    found = actions_of(page, page.right)[SYSTEM_BROWSER]
    assert not found.isEnabled() and "browser shows" in found.toolTip()
    found.trigger()
    assert stood_in.opened == []


@pytest.mark.parametrize("name", ["a.html", "A.HTM", "a.svg", "p.png", "a.JPG", "d.pdf", "n.txt", "d.json", "d.xml",
                                  "s.css", "s.js", "a.mp3", "v.webm"])
def test_what_a_browser_renders_is_offered(stood_in, name):
    page, host = stood_in.page, stood_in.host
    (host / name).write_text("x")
    page.right.list()
    select(page.right, name)
    found = actions_of(page, page.right)[SYSTEM_BROWSER]
    assert found.isEnabled(), found.toolTip()
    found.trigger()
    assert len(stood_in.opened) == 1 and stood_in.opened[0].endswith("/" + name)


@pytest.mark.parametrize("mode", [0o755, 0o700, 0o2644, 0o4644, 0o1644, 0o645, 0o654])
def test_an_executable_or_set_id_file_is_not_handed_over_even_with_a_browser_name(stood_in, mode):
    page, host = stood_in.page, stood_in.host
    path = host / "x.html"
    path.write_text("<p>x</p>")
    path.chmod(mode)
    page.right.list()
    select(page.right, "x.html")
    found = actions_of(page, page.right)[SYSTEM_BROWSER]
    assert not found.isEnabled() and "executable" in found.toolTip()
    found.trigger()
    assert stood_in.opened == []


def test_a_file_made_executable_or_a_link_after_the_listing_is_not_handed_over(stood_in):
    """The menu was drawn from the listing; the file is looked at again at the hand-over."""
    page, host = stood_in.page, stood_in.host
    (host / "x.html").write_text("<p>x</p>")
    page.right.list()
    select(page.right, "x.html")
    entry = page.right.by_name["x.html"]
    (host / "x.html").chmod(0o755)
    page.open_in_system_browser(page.right, entry)
    assert stood_in.opened == [] and "plain file" in page.message.text()
    (host / "x.html").unlink()
    (host / "x.html").symlink_to("/etc/hostname")
    page.open_in_system_browser(page.right, entry)
    assert stood_in.opened == []


def test_the_copy_of_an_agents_executable_or_unrendered_file_is_not_handed_over(stood_in):
    page, ws = stood_in.page, stood_in.ws
    (ws / "x.html").write_text("<p>agent</p>")
    (ws / "x.html").chmod(0o755)
    (ws / "tool.command").write_text("#!/bin/sh\n")
    page.left.list()
    for name in ("x.html", "tool.command"):
        select(page.left, name)
        assert not actions_of(page, page.left)[SYSTEM_BROWSER].isEnabled()
    page.open_in_system_browser(page.left, page.left.by_name["x.html"])  # (the entry as listed: asked anyway)
    from conftest import wait_until
    from PySide6.QtWidgets import QApplication
    wait_until(QApplication.instance(), lambda: bool(stood_in.opened), 2)
    assert stood_in.opened == []


def test_the_set_is_named_once_and_holds_no_program():
    suffixes = files_page.BROWSER_FILE_SUFFIXES
    assert all(s.startswith(".") and s == s.lower() for s in suffixes) and len(set(suffixes)) == len(suffixes)
    assert set(files_page.PAGE_SUFFIXES) <= set(suffixes)
    for bad in (".command", ".terminal", ".jar", ".pkg", ".dmg", ".app", ".sh", ".py", ".exe", ".bat", ".scpt",
                ".workflow", ".desktop", ".webloc", ".mht", ".mhtml", ".zip", ".pl", ".rb", ".php", ".ps1", ".vbs",
                ".msi", ".deb", ".rpm", ".appimage", ".service", ".plist", ".url", ".inetloc", ".lnk", ".swf"):
        assert bad not in suffixes
    assert files_page.browser_shows("A.PDF") and not files_page.browser_shows("a.pdf.command")
    assert not files_page.browser_shows("a.html\n") and not files_page.browser_shows(None)


def test_one_plain_file_predicate_serves_the_copies_and_the_hand_over():
    import stat
    from sandbox_ai_app import files
    for mode, plain in ((0o100644, True), (0o100600, True), (0o100755, False), (0o100744, False), (0o100645, False),
                        (0o102644, False), (0o104644, False), (0o101644, False), (0o040755, False), (0o120777, False)):
        assert files.is_plain_file(mode) is plain, oct(mode)


def test_a_copy_that_fails_leaves_nothing_behind(monkeypatch, tmp_path):
    """copy_for_system_browser: a copy that did not complete (changed meanwhile, a folder, an error) is removed with
    its folder - nothing half-written stays in the app's folder of hand-overs."""
    from sandbox_ai_app import files
    (tmp_path / "far").mkdir()
    (tmp_path / "far" / "r.html").write_text("<p>far</p>")
    made = []
    real = files_page.handed_out_folder

    def folder():
        made.append(real())
        return made[-1]
    monkeypatch.setattr(files_page, "handed_out_folder", folder)
    source = files.Root(str(tmp_path / "far"), sandbox=True)
    monkeypatch.setattr(files, "copy_entry", lambda *a, **k: SimpleNamespace(changed=["r.html"], files=1, directories=0))
    assert files_page.FilesPage.copy_for_system_browser(source, "r.html", "r.html") is None
    assert not os.path.exists(made[-1])

    def broken(*a, **k):
        open(os.path.join(made[-1], "r.html"), "w").write("half")
        raise OSError("disk full")
    monkeypatch.setattr(files, "copy_entry", broken)
    with pytest.raises(OSError):
        files_page.FilesPage.copy_for_system_browser(source, "r.html", "r.html")
    assert not os.path.exists(made[-1])
