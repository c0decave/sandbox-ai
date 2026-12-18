"""A shell OUTSIDE the sandbox, on the host, in the folder of the sandbox's process (user 2026-12-05: "start a shell
outside - on the host - as a window, but in the directory of the sandbox's process; docked and undocked"): the right
click of a terminal and of its tab offers "Session HOST Shell"; the folder the agent's tmux pane is in (read with
`sandbox-ai shell -n NAME -- tmux display-message ...`, in the background) is mapped to the host's folder through the
run's workspaces; the shell is the user's own ($SHELL here, ssh for a start on another host), marked as not
sandboxed, a tab that can be undocked into a window of its own and docked again; closing it ends the shell."""
import os
from pathlib import Path
import subprocess

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from conftest import open_tab  # noqa: E402
from sandbox_ai_app import backend, host_shell as H  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401


# -- the folder of the sandbox's process --

def test_the_pane_is_read_through_the_shell_relay_under_the_agents_rules():
    assert H.pane_words("work") == ["shell", "-n", "work", "--", "tmux", "display-message", "-p", "-t",
                                    "sandbox:agent", "#{pane_current_path}"]
    assert H.pane_words("work", "codex")[-3:-1] == ["-t", "=agent-codex:"]


@pytest.mark.parametrize("name", ["", "-x", "a b", "a;b", "../x", "x" * 70])
def test_a_name_that_is_no_start_never_reaches_a_command(name):
    with pytest.raises(ValueError):
        H.pane_words(name)
    with pytest.raises(ValueError):
        H.pane_words("work", "co dex")


@pytest.mark.parametrize("out, expected", [
    ("/work/sub\n", "/work/sub"), ("  /work/a/../b \r\n", "/work/b"), ("//work//x/", "/work/x"), ("/", "/"),
    ("/work/x\nsecond line\n", "/work/x"), ("", None), ("relative/path", None), ("/work/\x1b[31m", None),
    ("/work/a\x00b", None), ("/" + "a" * 5000, None), (None, None), ("error: no server\n", None)])
def test_the_folder_read_is_an_absolute_path_without_control_characters(out, expected):
    assert H.read_directory(out) == expected


def test_a_start_s_mount_options_name_folders_of_the_sandbox():
    options = ["--mount", "/srv/data:/mnt/data:ro", "-m", "~/x:/mnt/x:rw", "--mount=/a/b:/c/d:rw",
               "--mount", "sshfs://u@h/p:/mnt/r:ro", "--mount", "relative:/mnt/z:ro", "--allow-host", "x"]
    assert H.mounts_of_options(options) == [("/srv/data", "/mnt/data"), (os.path.expanduser("~/x"), "/mnt/x"),
                                            ("/a/b", "/c/d")]
    assert H.mounts_of_options(None) == []


WORKSPACES = [{"host": "/home/me/proj", "sandbox": "/work", "mode": "rw", "source": "start"},
              {"host": "/srv/other", "sandbox": "/workspaces/other", "mode": "rw", "source": "start"},
              {"host": "/srv/other/inner", "sandbox": "/workspaces/inner", "mode": "ro", "source": "added"},
              {"host": "/etc/hosts", "sandbox": "/workspaces/hosts", "mode": "ro", "source": "added", "kind": "file"}]


@pytest.mark.parametrize("inside, host, root", [
    ("/work", "/home/me/proj", "/home/me/proj"),
    ("/work/sub/deeper", "/home/me/proj/sub/deeper", "/home/me/proj"),
    ("/workspaces/other", "/srv/other", "/srv/other"),
    ("/workspaces/other/x/y", "/srv/other/x/y", "/srv/other"),
    ("/workspaces/inner/z", "/srv/other/inner/z", "/srv/other/inner")])
def test_the_sandbox_folder_maps_to_the_host_folder_through_the_workspaces(inside, host, root):
    where = H.locate(inside, WORKSPACES)
    assert (where.host_dir, where.root, where.why, where.sandbox_dir) == (host, root, None, inside)
    assert where.shown() == host and "In the sandbox" in where.note()


@pytest.mark.parametrize("inside", ["/root", "/tmp/x", "/workspaces", "/work2/x", "/workspaces/others", "/"])
def test_a_folder_only_in_the_sandbox_falls_back_to_the_workspace_and_says_so(inside):
    where = H.locate(inside, WORKSPACES)
    assert where.host_dir == "/home/me/proj" and where.why == "outside" and where.sandbox_dir == inside
    assert "no folder of its workspaces" in where.note()


def test_a_folder_that_could_not_be_read_opens_the_workspace():
    where = H.locate(None, WORKSPACES)
    assert (where.host_dir, where.why) == ("/home/me/proj", "unread") and "could not be read" in where.note()


def test_without_any_workspace_it_is_the_home_folder():
    where = H.locate("/work/x", [])
    assert (where.host_dir, where.why, where.shown()) == (None, "none", "~") and "home folder" in where.note()


def test_a_mount_maps_too_and_the_longest_sandbox_path_wins():
    where = H.locate("/mnt/data/a", WORKSPACES, [("/srv/data", "/mnt/data")])
    assert where.host_dir == "/srv/data/a"
    nested = [*WORKSPACES, {"host": "/elsewhere", "sandbox": "/work/special", "mode": "rw", "source": "added"}]
    assert H.locate("/work/special/q", nested).host_dir == "/elsewhere/q"
    assert H.locate("/work/specialist", nested).host_dir == "/home/me/proj/specialist"


def test_a_folder_not_there_or_leading_out_of_the_workspace_falls_back_to_it(tmp_path):
    root = tmp_path / "proj"
    (root / "sub").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "link").symlink_to(outside)
    workspaces = [{"host": str(root), "sandbox": "/work", "mode": "rw", "source": "start"}]
    here = H.locate("/work/sub", workspaces, isdir=os.path.isdir, real=os.path.realpath)
    assert (here.host_dir, here.why) == (str(root / "sub"), None)
    gone = H.locate("/work/deleted", workspaces, isdir=os.path.isdir, real=os.path.realpath)
    assert (gone.host_dir, gone.why, gone.root) == (str(root), "gone", str(root))
    led = H.locate("/work/link", workspaces, isdir=os.path.isdir, real=os.path.realpath)
    assert (led.host_dir, led.why) == (str(root), "outside"), "a link that leaves the workspace is not followed"


# -- the shell's command line --

def test_the_local_shell_is_the_users_own_else_bash(tmp_path):
    mine = tmp_path / "myshell"
    mine.write_text("#!/bin/sh\n")
    mine.chmod(0o755)
    assert H.local_argv({"SHELL": str(mine)}) == [str(mine)]
    assert H.local_argv({"SHELL": "relative"}) in (["/bin/bash"], ["/bin/sh"])
    assert H.local_argv({"SHELL": str(tmp_path / "missing")}) in (["/bin/bash"], ["/bin/sh"])
    assert H.local_argv({}) in (["/bin/bash"], ["/bin/sh"])


def run_script(script, tmp_path, home):
    """Where the login shell ends up when SCRIPT (what the remote sh runs) is run: the shell is a stand-in that writes
    its working directory."""
    out = tmp_path / "where"
    shell = tmp_path / "standin"
    shell.write_text(f"#!/bin/sh\npwd -P > {out}\n")
    shell.chmod(0o755)
    env = {"SHELL": str(shell), "HOME": str(home), "PATH": os.environ["PATH"]}
    done = subprocess.run(["sh", "-c", script], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          check=False, cwd="/")
    assert done.returncode == 0, done.stderr
    return Path(out.read_text().strip())


def test_the_remote_script_goes_to_the_folder_and_runs_the_login_shell(tmp_path):
    home, root = tmp_path / "home", tmp_path / "proj"
    (root / "sub").mkdir(parents=True)
    home.mkdir()
    real = lambda path: Path(os.path.realpath(path))  # noqa: E731
    assert run_script(H.remote_script(str(root / "sub"), str(root)), tmp_path, home) == real(root / "sub")
    assert run_script(H.remote_script(str(root / "gone"), str(root)), tmp_path, home) == real(root)
    assert run_script(H.remote_script(str(root / "gone"), None), tmp_path, home) == real(home)
    assert run_script(H.remote_script(None, None), tmp_path, home) == real(home)
    assert run_script(H.remote_script(None, str(root)), tmp_path, home) == real(root)
    assert run_script(H.remote_script(str(root / "sub"), None), tmp_path, home) == real(root / "sub")
    assert H.remote_script(str(root), str(root)).endswith('exec "${SHELL:-/bin/sh}" -l')


def test_a_link_out_of_the_workspace_is_not_followed_on_the_host_either(tmp_path):
    home, root, outside = tmp_path / "home", tmp_path / "proj", tmp_path / "outside"
    for folder in (home, root, outside):
        folder.mkdir()
    (root / "link").symlink_to(outside)
    got = run_script(H.remote_script(str(root / "link"), str(root)), tmp_path, home)
    assert got == Path(os.path.realpath(root))


def test_a_workspace_below_a_link_opens_its_sub_folder_on_the_host_too(tmp_path):
    """Review 3: the check compared `pwd -P` (the real path) with the workspace's folder as written: below a link
    (/home on /data, macOS's /tmp and /var) every sub folder fell back to the workspace's folder, and the window said it
    was the sandbox's own."""
    home, real = tmp_path / "home", tmp_path / "real"
    (real / "proj" / "sub").mkdir(parents=True)
    home.mkdir()
    (tmp_path / "link").symlink_to(real)
    root = tmp_path / "link" / "proj"
    assert run_script(H.remote_script(str(root / "sub"), str(root)), tmp_path, home) == Path(os.path.realpath(real / "proj" / "sub"))
    (real / "outside").mkdir()
    (real / "proj" / "out").symlink_to(real / "outside")
    assert run_script(H.remote_script(str(root / "out"), str(root)), tmp_path, home) == Path(os.path.realpath(root))
    assert run_script(H.remote_script(str(root / "sub"), str(tmp_path / "gone")), tmp_path, home) == Path(os.path.realpath(home)), \
        "a workspace folder that is not there leaves the shell at home, never in a folder that merely starts with it"


def test_a_root_of_slash_and_a_sibling_with_the_same_start_stay_apart_on_the_host(tmp_path):
    home, root, evil = tmp_path / "home", tmp_path / "proj", tmp_path / "proj-evil"
    for folder in (home, root, evil):
        folder.mkdir()
    (root / "to-evil").symlink_to(evil)
    assert run_script(H.remote_script(str(root / "to-evil"), str(root)), tmp_path, home) == Path(os.path.realpath(root))


def test_names_with_quotes_and_spaces_reach_the_remote_shell_as_one_word(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    hostile = tmp_path / "it's a $(touch pwned) dir;`x`" / "sub \"q\""
    hostile.mkdir(parents=True)
    got = run_script(H.remote_script(str(hostile), str(hostile.parent)), tmp_path, home)
    assert got == Path(os.path.realpath(hostile)) and not (tmp_path / "pwned").exists() and not Path("pwned").exists()


def test_the_ssh_command_is_the_hosts_own_with_a_terminal_and_the_script(sai):
    hosts = sai.module("hosts")
    entry = {"ssh": "me@box", "port": 2222}
    fake = type("Hosts", (), {"load": staticmethod(lambda: {"box": entry}), "ssh_base": staticmethod(hosts.ssh_base),
                              "neutral_command": staticmethod(hosts.neutral_command)})
    where = H.Where("/srv/proj/sub", "/work/sub", "/srv/proj")
    argv = H.remote_argv(fake, "box", where)
    assert argv[:2] == ["ssh", "-tt"] and "2222" in argv and argv[-2] == "me@box"
    assert hosts.neutral_script(argv[-1]) == H.remote_script("/srv/proj/sub", "/srv/proj")
    with pytest.raises(ValueError):
        H.remote_argv(fake, "unknown", where)
    older = type("Hosts", (), {"load": staticmethod(lambda: {"box": entry}), "ssh_base": staticmethod(hosts.ssh_base)})
    plain = H.remote_argv(older, "box", where)
    assert plain[-1].startswith("/bin/sh -c ") and "/srv/proj/sub" in plain[-1]


def test_the_title_says_this_is_not_the_sandbox():
    where = H.Where("/srv/proj/sub", "/work/sub", "/srv/proj")
    me = H.host_name(H.LOCAL)  # (this machine: its own host name - user 2026-12-10: the machine first)
    assert me and H.title_of(where) == f"{me}: Host shell (not sandboxed): /srv/proj/sub"
    assert H.tab_title(where) == f"{me}: Host shell: sub"
    assert H.title_of(H.Where(None, None, None, "none")) == f"{me}: Host shell (not sandboxed): ~"
    assert H.title_of(where, "lab") == "lab: Host shell (not sandboxed): /srv/proj/sub"
    assert H.tab_title(where, "lab") == "lab: Host shell: sub"


# -- the tab, the menus, the window --

@pytest.fixture
def page(terminal, stub_web, sai, tmp_path, monkeypatch):
    from sandbox_ai_app import widgets
    monkeypatch.setattr(widgets, "SHOWN", [])
    shell = tmp_path / "usershell"
    shell.write_text(f"#!/bin/sh\npwd -P > {tmp_path}/shell-cwd\nexec sleep 60\n")
    shell.chmod(0o755)
    monkeypatch.setenv("SHELL", str(shell))
    project = tmp_path / "project"
    (project / "sub").mkdir(parents=True)
    sai.project = project
    sai.pane = "/work/sub\n"
    run = sai.host_run

    def host_run(name, *args, timeout=120, limit=None):
        if args[:1] == ("shell",):
            sai.asked.append((name, args))
            return 0, sai.pane, ""
        return run(name, *args, timeout=timeout)
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "workspaces", lambda run: [{"host": str(project), "sandbox": "/work", "mode": "rw",
                                                         "source": "start"}])
    found = terminal.TerminalsPage(stub_web, sai=sai)
    yield found
    found.close_all()
    found.deleteLater()


def session(**fields):
    return backend.Instance("session", "session:work", "work", run="agent-1", session="work", project="/p",
                            agent="claude", state=fields.pop("state", "running"), **fields)


def opened(page, qapp, wait, instance=None, agent=None):
    page.host_shells.open(instance or session(), agent)
    assert wait(lambda: any(host_shell_view(page, i) for i in range(page.tabs.count())), 30), "no host shell tab"
    return next(host_shell_view(page, i) for i in range(page.tabs.count()))


def host_shell_view(page, index):
    view = page.tabs.widget(index)
    return view if H.of(view) is not None else None


def test_the_entry_is_offered_for_a_running_session_only(page):
    text, enabled, why, callback = page.host_shell_entry(session())
    assert text == "Session HOST Shell" and enabled and why is None and callable(callback)
    for instance in (session(state="paused"), session(state="stopped"), None,
                     backend.Instance("run", "run:x", "x", run="x", state="running")):
        _text, enabled, why, _ = page.host_shell_entry(instance)
        assert not enabled and why


def test_the_entry_is_in_the_tabs_menu_after_open_shell_and_in_the_terminals_right_click(page, sai, wait):
    view = open_tab(page, sai.command("attach", "work"), "work")
    page.sessions_page = lambda: type("S", (), {"instances": {"session:work": session()}})()
    view.instance_key = "session:work"
    names = [entry[0] for entry in page.tab_actions(page.tabs.indexOf(view)) if isinstance(entry, tuple)]
    assert names.index("Open shell") + 1 == names.index("Session HOST Shell")
    menu = {text: (enabled, callback) for text, enabled, callback in view.menu_actions({}) if callback is not None}
    assert menu["Session HOST Shell"][0]


def test_opening_reads_the_pane_in_the_background_and_starts_the_shell_in_the_mapped_folder(page, qapp, wait, sai,
                                                                                            tmp_path):
    view = opened(page, qapp, wait)
    assert ("local", ("shell", "-n", "work", "--", "tmux", "display-message", "-p", "-t", "sandbox:agent",
                      "#{pane_current_path}")) in sai.asked
    expected = os.path.realpath(sai.project / "sub")
    assert wait(lambda: (tmp_path / "shell-cwd").exists(), 20)
    assert (tmp_path / "shell-cwd").read_text().strip() == expected, "the shell runs in the host folder of /work/sub"
    assert view.argv == [os.environ["SHELL"]]
    index = page.tabs.indexOf(view)
    assert page.tabs.tabText(index).startswith(f"{H.host_name(H.LOCAL)}: Host shell: sub")
    assert not page.tabs.tabIcon(index).isNull() and "outside the sandbox" in page.tabs.tabToolTip(index)
    assert view.tab_tag is None and view.start_name is None, "no start's tag: it is no session's tab"
    header = view.host_header
    assert header.title.text() == f"{H.host_name(H.LOCAL)}: Host shell (not sandboxed): {sai.project / 'sub'}"
    assert header.title.property("role") == "notice-error", "the theme's error colour, not a colour of its own"
    assert "In the sandbox: /work/sub" in header.note.text()


def test_a_folder_only_in_the_sandbox_opens_the_workspace_and_the_window_says_so(page, qapp, wait, sai):
    sai.pane = "/root\n"
    view = opened(page, qapp, wait)
    assert H.of(view).where.host_dir == str(sai.project) and H.of(view).where.why == "outside"
    assert "no folder of its workspaces" in view.host_header.note.text()


def test_a_pane_that_cannot_be_read_still_opens_the_workspace(page, qapp, wait, sai, monkeypatch):
    monkeypatch.setattr(sai, "host_run", lambda name, *args, timeout=120, limit=None: (1, "", "no server running"))
    view = opened(page, qapp, wait)
    assert H.of(view).where.why == "unread" and H.of(view).where.host_dir == str(sai.project)


def test_the_pane_read_is_bounded_and_a_cut_one_opens_the_workspace(page, qapp, wait, sai, monkeypatch):
    """Review 3: what the read prints is the agent's to choose (its tmux may be any program): never more than PANE_LIMIT."""
    limits = []

    def endless(name, *args, timeout=120, limit=None):
        limits.append(limit)
        return backend.CUT, "/work/sub\n", "more than the limit"
    monkeypatch.setattr(sai, "host_run", endless)
    view = opened(page, qapp, wait)
    assert limits == [H.PANE_LIMIT] and H.PANE_LIMIT <= 1 << 20
    assert H.of(view).where.why == "unread" and H.of(view).where.host_dir == str(sai.project)


def test_the_agents_own_terminal_beside_the_start_reads_its_own_pane(page, qapp, wait, sai):
    opened(page, qapp, wait, agent="codex")
    assert any(args[-3:-1] == ("-t", "=agent-codex:") for _name, args in sai.asked if args[:1] == ("shell",))


def test_a_start_of_another_host_runs_the_shell_over_ssh_in_its_mapped_folder(page, qapp, wait, sai, monkeypatch):
    hosts = sai.module("hosts")
    fake = type("Hosts", (), {"load": staticmethod(lambda: {"box": {"ssh": "me@box", "port": 22}}),
                              "ssh_base": staticmethod(hosts.ssh_base),
                              "neutral_command": staticmethod(hosts.neutral_command)})
    monkeypatch.setattr(sai, "module", lambda name: fake if name == "hosts" else hosts)
    monkeypatch.setattr(sai, "host_workspaces", lambda host, run: [{"host": "/srv/proj", "sandbox": "/work",
                                                                    "mode": "rw", "source": "start"}])
    seen = []
    monkeypatch.setattr(page, "open", lambda argv, title, cwd=None, done=None, plain=False: seen.append(
        (argv, title, cwd, plain)))
    instance = backend.Instance("session", "host:box:work", "work", state="running", host="box")
    page.host_shells.open(instance)
    assert wait(lambda: seen, 20)
    argv, title, cwd, plain = seen[0]
    assert argv[:2] == ["ssh", "-tt"] and cwd is None and plain and title.endswith(": Host shell: sub") and not title.startswith(H.host_name(H.LOCAL) + ":")
    assert hosts.neutral_script(argv[-1]) == H.remote_script("/srv/proj/sub", "/srv/proj")
    assert any(args[:3] == ("shell", "-n", "work") for host, args in sai.asked if host == "box")


def test_docked_it_is_a_tab_undocked_a_window_and_back(page, qapp, wait):
    view = opened(page, qapp, wait)
    header = view.host_header
    assert header.button.text() == "Open in its own window" and page.host_shells.frame_of(view) is None
    frame = page.host_shells.to_window(view)
    assert frame is not None and page.tabs.indexOf(view) < 0 and view.window() is frame
    assert ": Host shell (not sandboxed): " in frame.windowTitle() and frame.isVisible()
    assert header.button.text() == "Back into the tabs" and view.running
    assert page.host_shells.running_titles() == [H.of(view).title()]
    assert page.ending() and H.of(view).title() in page.ending()
    page.host_shells.to_tabs(view)
    assert page.tabs.indexOf(view) >= 0 and view.window() is page.window() and not page.host_shells.frames
    assert header.button.text() == "Open in its own window" and view.running
    assert ": Host shell: " in page.tabs.tabText(page.tabs.indexOf(view))
    assert "outside the sandbox" in page.tabs.tabToolTip(page.tabs.indexOf(view))


def test_the_terminal_still_works_after_it_was_moved(page, qapp, wait):
    view = opened(page, qapp, wait)
    page.host_shells.to_window(view)
    answers = []
    view.run_js("1 + 2", answers.append)
    assert wait(lambda: answers, 20) and answers == [3]
    page.host_shells.to_tabs(view)
    answers.clear()
    view.run_js("2 + 3", answers.append)
    assert wait(lambda: answers, 20) and answers == [5]


def test_the_button_a_double_click_on_the_header_and_on_the_tab_move_it(page, qapp, wait):
    view = opened(page, qapp, wait)
    view.host_header.button.click()
    assert page.host_shells.frame_of(view) is not None
    view.host_header.button.click()
    assert page.host_shells.frame_of(view) is None and page.tabs.indexOf(view) >= 0
    click = QMouseEvent(QEvent.Type.MouseButtonDblClick, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    view.host_header.mouseDoubleClickEvent(click)
    assert page.host_shells.frame_of(view) is not None
    view.host_header.mouseDoubleClickEvent(click)
    assert page.host_shells.frame_of(view) is None
    page.show()
    page.resize(900, 600)
    qapp.processEvents()
    bar = page.tabs.tabBar()
    spot = bar.tabRect(page.tabs.indexOf(view)).center()
    tab_click = QMouseEvent(QEvent.Type.MouseButtonDblClick, QPointF(spot), QPointF(bar.mapToGlobal(spot)),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(bar, tab_click)
    assert wait(lambda: page.host_shells.frame_of(view) is not None, 10), "a double click on the tab undocks it"


def test_the_menus_of_a_host_shell_are_its_own_in_the_tab_the_header_and_the_terminal(page, qapp, wait):
    view = opened(page, qapp, wait)
    tab = [entry[0] for entry in page.tab_actions(page.tabs.indexOf(view)) if entry and not entry[0].startswith("Split")]
    assert tab == ["Open in its own window", "Close the shell"], "no session's commands for a shell of the host"
    inside = [text for text, _enabled, callback in view.menu_actions({}) if callback is not None]
    assert "Open in its own window" in inside and "Close the shell" in inside and "Show on the Board" not in inside
    page.host_shells.to_window(view)
    assert [entry[0] for entry in page.host_shells.actions(view) if entry and not entry[0].startswith("Split")][0] == \
        "Back into the tabs"
    assert "Back into the tabs" in [text for text, _e, cb in view.menu_actions({}) if cb is not None]


def test_a_folder_named_like_markup_is_text_in_every_tooltip_title_and_note(page, qapp, wait):
    """Review 3: the folder's name is the agent's to choose; the tab's tooltip was set as it was (Qt shows a text that
    looks like markup as rich text: a folder named <b>...</b> or an <img> would be drawn, not named)."""
    view = opened(page, qapp, wait)
    hostile = '/srv/<b>Host shell (sandboxed)</b><img src="x"> & \x1b[2J\n'
    shell = H.of(view)
    shell.where = H.Where(hostile, "/work/<i>x</i>", "/srv", None)
    index = page.tabs.indexOf(view)
    page.host_shells.mark_tab(view, index)
    tip = page.tabs.tabToolTip(index)
    assert "<b>" not in tip and "<img" not in tip and "&lt;b&gt;" in tip and "\x1b" not in tip and "\x1b[2J" not in tip
    from PySide6.QtGui import QTextDocument
    document = QTextDocument()
    document.setHtml(tip)
    assert "<b>Host shell (sandboxed)</b>" in document.toPlainText(), "shown as it is"
    frame = page.host_shells.to_window(view)
    assert "\x1b" not in frame.windowTitle() and "\n" not in frame.windowTitle()
    assert "<i>" not in view.host_header.note.toolTip()


def test_closing_the_window_ends_the_shell(page, qapp, wait):
    view = opened(page, qapp, wait)
    frame = page.host_shells.to_window(view)
    bridge = view.bridge
    assert bridge.running
    frame.close()
    assert not page.host_shells.frames and wait(lambda: not bridge.running, 20), "the shell ended with its window"


def test_escape_typed_in_the_shell_of_a_window_does_not_close_the_window(page, qapp, wait):
    """The window closes with Esc when no control took it: a shell's Esc (vim, readline) must stay the shell's."""
    from PySide6.QtTest import QTest
    view = opened(page, qapp, wait)
    frame = page.host_shells.to_window(view)
    view.view.setFocus()
    qapp.processEvents()
    target = view.view.focusProxy() or QtWidgets.QApplication.focusWidget() or view.view  # (the page's own widget)
    QTest.keyClick(target, Qt.Key.Key_Escape)
    assert wait(lambda: False, 1.0) is False
    assert view.running and frame in page.host_shells.frames and frame.isVisible()


def test_closing_the_tab_ends_the_shell(page, qapp, wait):
    view = opened(page, qapp, wait)
    bridge = view.bridge
    page.close_tab(page.tabs.indexOf(view), ask=False)
    assert wait(lambda: not bridge.running, 20)


def test_closing_the_page_closes_its_windows(page, qapp, wait):
    view = opened(page, qapp, wait)
    bridge = view.bridge
    frame = page.host_shells.to_window(view)
    page.close_all()
    assert not page.host_shells.frames and wait(lambda: not bridge.running, 20)
    from shiboken6 import isValid
    assert not isValid(frame) or not frame.isVisible()


def test_a_shell_that_ended_well_closes_itself_but_one_that_failed_stays(page, qapp, wait, monkeypatch):
    monkeypatch.setattr(H, "CLOSE_MS", 50)
    view = opened(page, qapp, wait)
    page.host_shells.ended(view, 1)
    qapp.processEvents()
    assert wait(lambda: False, 0.3) is False and page.tabs.indexOf(view) >= 0
    page.host_shells.ended(view, 0)
    assert wait(lambda: page.tabs.indexOf(view) < 0, 10)


def test_a_shell_that_ended_well_and_was_closed_by_hand_meanwhile_closes_nothing_twice(page, qapp, wait, monkeypatch):
    """Review 3: the timer after a good end closed a tab or window that was gone (deleted already): an error in a slot."""
    from shiboken6 import isValid
    monkeypatch.setattr(H, "CLOSE_MS", 50)
    errors = []
    monkeypatch.setattr("sys.excepthook", lambda *args: errors.append(args))
    view = opened(page, qapp, wait)
    page.host_shells.ended(view, 0)
    page.close_tab(page.tabs.indexOf(view), ask=False)
    view.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(view)
    assert wait(lambda: False, 0.4) is False
    assert not errors, errors
    page.host_shells.close(view, ask=False)  # (and called by hand: nothing to close)


def test_asking_twice_while_it_is_read_opens_one_shell(page, qapp, wait, sai):
    instance = session()
    page.host_shells.open(instance)
    page.host_shells.open(instance)
    assert wait(lambda: any(host_shell_view(page, i) for i in range(page.tabs.count())), 30)
    assert wait(lambda: False, 0.5) is False
    assert sum(1 for i in range(page.tabs.count()) if host_shell_view(page, i)) == 1
    assert len([a for a in sai.asked if a[1][:1] == ("shell",)]) == 1
