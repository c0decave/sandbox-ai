"""What the app costs while it only sits there (user report: "enormous losses in places"): no Python start for a
look at another host (ssh directly, as `sandbox-ai hosts run` would, through the host's shared connection), one Podman
listing kept a while for every look at what runs, a run's folder of answered questions listed again only when it
changed, the Sandboxes tree updated in place (not built again at every look), the navigation not repainted at every
scan of the questions; an idle window starts no `sandbox-ai` command, and every page shows within a bound generous
enough for CI. At the start (a lazy window, as the app makes it): only the first pages, the others when shown or in
idle time - and then the window is the same as one made at once."""
import json
import os
import subprocess
import threading
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from sandbox_ai_app import backend, terminal, widgets  # noqa: E402

from test_projects import ask, close, env, fake_run, project  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

IDLE = 6.0  # seconds the window idles in the idle test
MAX_SHOW = 1.0  # seconds a page may take to show (generous: CI machines are slow; here it is ~10-60 ms)


def fake_programs(env, ssh_out="[]"):
    """A fake ssh that answers SSH_OUT (and notes each call) and a fake podman that lists no pod (and notes each
    call), first on PATH; returns the folder of their notes."""
    bin_dir, notes = env / "bin", env / "notes"
    bin_dir.mkdir(exist_ok=True)
    notes.mkdir(exist_ok=True)
    (bin_dir / "ssh").write_text(f"#!/bin/sh\necho \"$*\" >> {notes}/ssh\necho '{ssh_out}'\nexit 0\n")
    (bin_dir / "podman").write_text(f"#!/bin/sh\necho \"$*\" >> {notes}/podman\necho '[]'\nexit 0\n")
    for name in ("ssh", "podman"):
        (bin_dir / name).chmod(0o755)
    return bin_dir, notes


def calls(notes, name):
    path = notes / name
    return path.read_text().splitlines() if path.exists() else []


def add_host(env, name="h1"):
    config = env / "config" / "sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "hosts.json").write_text(json.dumps({"version": 1, "hosts": {name: {"ssh": f"u@{name}.invalid"}}}))


@pytest.fixture
def started(monkeypatch):
    """Every command started (its argv), from any thread."""
    seen = []
    original = subprocess.Popen.__init__

    def note(self, args, *a, **k):
        seen.append([str(arg) for arg in (args if isinstance(args, (list, tuple)) else [args])])
        return original(self, args, *a, **k)
    monkeypatch.setattr(subprocess.Popen, "__init__", note)
    return seen


def python_starts(seen):
    """The sandbox-ai commands among SEEN (a Python start each: main.py, or a module of sandbox-ai run as a script)."""
    return [argv for argv in seen if any(arg.endswith("main.py") or arg.endswith("hosts.py") for arg in argv[:3])]


def test_another_host_is_read_through_ssh_without_a_python_start(env, monkeypatch, started):
    bin_dir, notes = fake_programs(env)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ.get('PATH', '')}")
    monkeypatch.setenv("SANDBOX_AI_SSH_MULTIPLEX", "0")  # one ssh per read here; the shared connection: below
    add_host(env)
    sai = backend.SandboxAI()
    assert sai.host_questions("h1") == []
    assert not python_starts(started), started
    assert started[-1][0] == "ssh" and terminal.neutral_script(started[-1][-1]).endswith("approvals list --state all --json; fi")
    assert len(calls(notes, "ssh")) == 1
    # What the command line would be, as sandbox-ai's own `hosts run` builds it.
    assert started[-1] == sai.module("hosts").argv("h1", ["approvals", "list", "--state", "all", "--json"])
    # A host it does not know: sandbox-ai's own command answers (in its own words).
    status, _, err = sai.host_run("nowhere", "approvals", "list", "--json", timeout=60)
    assert status != 0 and "nowhere" in err and python_starts(started)


def shared_ssh(env, monkeypatch, refuse=False):
    """A fake ssh that notes each call; with REFUSE it says what ssh says when a shared connection refuses a session
    (exit status 255, nothing reached the host) to every call through one. The hosts module's shared connection is
    faked around it: (sai, notes, what ensure_master and stop_master were asked)."""
    bin_dir, notes = env / "bin", env / "notes"
    bin_dir.mkdir(exist_ok=True)
    notes.mkdir(exist_ok=True)
    refusal = "case \"$*\" in *ControlPath=*) echo 'mux_client_request_session: session request failed: Session " \
        "open refused by peer' >&2; exit 255;; esac\n" if refuse else ""
    (bin_dir / "ssh").write_text(f"#!/bin/sh\necho \"$*\" >> {notes}/ssh\n{refusal}echo '[]'\nexit 0\n")
    (bin_dir / "ssh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ.get('PATH', '')}")
    add_host(env)
    sai = backend.SandboxAI()
    hosts = sai.module("hosts")
    socket = env / "control"
    socket.write_text("")  # (stands for the socket: it exists)
    asked = {"ensure": 0, "stop": []}

    def ensure(entry, path, runner=None, deadline=None):
        asked["ensure"] += 1
        return True
    monkeypatch.setattr(hosts, "control_path", lambda entry, platform=None: socket)
    monkeypatch.setattr(hosts, "ensure_master", ensure)
    monkeypatch.setattr(hosts, "stop_master", lambda entry, path=None, runner=None, timeout=5, how="exit":
                        asked["stop"].append(how))
    return sai, notes, socket, asked


def test_a_host_is_read_through_its_shared_connection(env, monkeypatch, started):
    """Every read of a host goes through its shared SSH connection (no new connection, key exchange and login on the
    host every few seconds); the connection is checked or started once, then trusted while it carries the reads."""
    sai, notes, socket, asked = shared_ssh(env, monkeypatch)
    for _ in range(5):
        assert sai.host_questions("h1") == []
        assert sai.host_instances("h1") == []
    assert asked["ensure"] == 1 and asked["stop"] == []
    lines = calls(notes, "ssh")
    assert len(lines) == 10 and all(f"ControlPath={socket}" in line and "ControlMaster=no" in line for line in lines)
    assert started[-1] == sai.module("hosts").argv("h1", ["list", "--json"], control=socket)
    assert not python_starts(started)
    # Older than MASTER_TRUSTED: asked again once.
    monkeypatch.setattr(backend, "MASTER_TRUSTED", 0)
    sai.host_questions("h1")
    assert asked["ensure"] == 2


def test_a_shared_connection_that_refuses_is_left_and_the_read_runs_on_its_own(env, monkeypatch):
    sai, notes, socket, asked = shared_ssh(env, monkeypatch, refuse=True)
    assert sai.host_questions("h1") == []  # answered all the same, on a connection of its own
    lines = calls(notes, "ssh")
    assert len(lines) == 2 and "ControlPath" in lines[0] and "ControlPath" not in lines[1]
    assert asked["stop"] == ["stop"]  # the master takes no new sessions; the next read starts a new one
    sai.host_questions("h1")
    assert asked["ensure"] == 2


def make_lazy(monkeypatch, **kw):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    w = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0, lazy=True, **kw)
    if w.tray is not None:
        w.tray.hide()
        w.tray = None
    return w


def window_facts(w):
    """What must be the same in a window made at once and in a lazy one once every page is made."""
    from sandbox_ai_app.ui import PAGES
    tips = {key: sorted(button.tip_id for button in buttons) for key, buttons in w.help_buttons.items()}
    kept = sorted(view.state_key for view in w.findChildren(QtWidgets.QAbstractItemView)
                  if getattr(view, "state_key", None))
    frames = [type(w.pages.widget(index)).__name__ for index in range(w.pages.count())]
    shown = [w.pages.frame_of(w.built(key)) is not None for key, _ in PAGES]
    return tips, kept, frames, shown, sorted(w.help_missing)


def test_a_lazy_window_makes_only_its_first_pages_and_the_others_when_shown(qapp, env, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from sandbox_ai_app import ui
    w = make_lazy(monkeypatch)
    try:
        built = [key for key, _ in ui.PAGES if w.built(key) is not None]
        assert sorted(built) == sorted(ui.FIRST_PAGES), built
        assert w.pages.count() == len(ui.PAGES)  # every page has its place (an empty one until it is made)
        assert w.current_page() == "board" and w.built("kits") is None  # (the Start page, as its Board)
        w.show_page("kits")  # shown: made, in its place, linked
        assert w.built("kits") is not None and w.pages.currentWidget() is w.kits and w.current_page() == "kits"
        assert w.pages.frame_of(w.kits) is not None and "kits" in w.help_buttons
        assert getattr(w.kits.table, "state_key", None) == "kits"
        assert w.built("images") is None
        w.images.filter.setText("x")  # asked for by name: made at once
        assert w.built("images") is not None and w.state.section("texts").get("images-filter") == "x"
    finally:
        close(w)


def test_a_lazy_window_ends_as_one_made_at_once(qapp, env, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from test_projects import make_window
    eager = make_window(monkeypatch)
    try:
        facts = window_facts(eager)
    finally:
        close(eager)
    w = make_lazy(monkeypatch)
    try:
        w.build_pages()
        assert window_facts(w) == facts
        assert w.help_missing == []
        # The links between pages made at different times: a host removed on the Hosts page leaves the others.
        w.sandboxes.remote_names = ["gone"]
        w.sandboxes.remote["gone"] = []
        w.hosts.host_removed.emit("gone")
        assert "gone" not in w.sandboxes.remote
    finally:
        close(w)


def test_a_page_made_later_shows_the_current_project(qapp, env, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    folder = project(env, "p")
    w = make_lazy(monkeypatch)
    try:
        assert w.set_project(str(folder))
        assert w.built("kits") is None
        assert w.kits.project == os.path.realpath(folder)
    finally:
        close(w)


def test_the_other_pages_are_made_in_idle_time_and_never_under_the_hand(qapp, env, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from sandbox_ai_app import ui
    monkeypatch.setattr(ui, "LAZY_START", 0)
    monkeypatch.setattr(ui, "LAZY_STEP", 1)
    monkeypatch.setattr(ui, "LAZY_BUSY", 100.0)  # (the reads of this test's pages never hold the build up)
    w = make_lazy(monkeypatch)
    try:
        w.resize(1200, 800)
        w.show()
        deadline = time.monotonic() + 5
        while w.idle_build is None and time.monotonic() < deadline:  # the first paint starts it
            qapp.processEvents()
            time.sleep(0.01)
        assert w.idle_build is not None
        # Someone works with the window: nothing is made meanwhile. (Marked first: a step of the build already due
        # when the hand comes may still finish - on a slow CI runner one did - only none after it.)
        if getattr(w, "input_watch", None) is not None:
            w.input_watch.last = time.monotonic()
        qapp.processEvents()
        before = [key for key, _ in ui.PAGES if w.built(key) is not None]
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            if getattr(w, "input_watch", None) is not None:
                w.input_watch.last = time.monotonic()
            qapp.processEvents()
            time.sleep(0.005)
        assert [key for key, _ in ui.PAGES if w.built(key) is not None] == before
        deadline = time.monotonic() + 30
        while any(w.built(key) is None for key, _ in ui.PAGES) and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.005)
        assert all(w.built(key) is not None for key, _ in ui.PAGES)
        assert w.input_watch.app is None  # the watch of the mouse and keyboard ends with the last page
        assert w.help_missing == []
    finally:
        close(w)


def test_one_podman_listing_serves_runs_and_sessions_for_a_while(env, monkeypatch):
    bin_dir, notes = fake_programs(env)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ.get('PATH', '')}")
    workspace = project(env, "p")
    # A stopped Podman session: whether its pod still runs is asked of Podman.
    folder = env / "state" / "sandbox-ai" / "sessions" / "kept"
    (folder / "home").mkdir(parents=True)
    (folder / "session.json").write_text(json.dumps({"agent": "codex", "options": [], "backend": "podman",
                                                    "pod": "agent-codex-0123abcd", "workspace": str(workspace),
                                                    "cwd": str(workspace), "created": "2026-11-02T09:00:00Z"}))
    sai = backend.SandboxAI()
    liveness = sai.module("liveness")
    assert sai.module("sessions").liveness() is liveness and sai.module("net").liveness() is liveness
    assert liveness.CACHE_SECONDS >= backend.PODS_CACHE_SECONDS
    for _ in range(3):  # three looks within the time a listing is kept
        sai.instances()
    assert len(calls(notes, "podman")) == 1
    sai.forget_pods()  # after an action: asked afresh
    sai.instances()
    assert len(calls(notes, "podman")) == 2


def test_a_quiet_folder_of_answered_questions_is_not_listed_again(env, monkeypatch):
    run = fake_run(env, "claude-abc", project(env, "p"))
    for index in range(50):
        ask(run, f"1-{index}-1", kind="net", host=f"h{index}.example.org", port=443)
        (run / "approvals" / f"1-{index}-1.done").write_text(json.dumps({"decision": "allow", "scope": "once"}))
    ask(run, "2-1-1", kind="net", host="example.org", port=443)
    past = time.time() - 60
    os.utime(run / "approvals", (past, past))
    listed = []
    original = os.scandir
    monkeypatch.setattr(backend.os, "scandir", lambda path: listed.append(str(path)) or original(path))
    cache = backend.QuestionCache()
    runs = {"claude-abc": {"directory": str(run)}}
    first = cache.scan(runs)
    assert len(first[0]) == 1 and len(first[1]) == 50 and len(listed) == 1
    assert cache.scan(runs) == first and len(listed) == 1, "a folder that did not change is not read again"
    (run / "approvals" / "2-1-1.done").write_text(json.dumps({"decision": "deny", "scope": "once"}))
    pending, answered = cache.scan(runs)
    assert len(listed) == 2 and pending == [] and len(answered) == 51
    assert {q["id"]: q["result"] for _, _, q in answered}["2-1-1"]["decision"] == "deny"


def test_the_sandboxes_tree_is_updated_in_place(qapp, env):
    from sandbox_ai_app import theme, ui
    page = ui.SandboxesPage(backend.SandboxAI(), lambda *a, **k: None)
    try:
        page.timer.stop()
        page.remote_timer.stop()

        def instance(name, state="running"):
            return backend.Instance("session", f"session:{name}", name, run=f"claude-{name}", session=name,
                                    state=state, agent="claude", project="/p")
        page.apply(([instance("a"), instance("b")], []), None)
        items = page.table.every_item()
        texts = [item.text(0) for item in items]
        page.apply(([instance("a"), instance("b")], []), None)  # the next look finds the same
        assert page.table.every_item() == items and [item.text(0) for item in items] == texts
        page.apply(([instance("a"), instance("b", "paused")], []), None)  # a cell changed: set in place
        assert page.table.every_item() == items
        b = next(item for item in items if item.text(1) == "b")
        assert "paused" in b.text(6).lower() and b.foreground(0).color().name() == QColor(theme.color("warn")).name()
        page.apply(([instance("a"), instance("b", "running")], []), None)
        assert b.foreground(0).color().name() == QColor(theme.color("ok")).name()
        page.apply(([instance("a")], []), None)  # a row went: built again
        assert [item.text(1) for item in page.table.start_items()] == ["a"]
    finally:
        page.close()


def test_an_idle_window_starts_no_sandbox_ai_command_and_repaints_nothing(qapp, env, monkeypatch):
    bin_dir, notes = fake_programs(env)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ.get('PATH', '')}")
    add_host(env)
    run = fake_run(env, "claude-abc", project(env, "p"))
    ask(run, "1-2-3", kind="net", host="example.org", port=600)  # an open question: the count stays at 1
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    sai = backend.SandboxAI()
    # What this window starts (pages of other tests may still poll in this process): its commands - a Python start
    # each unless the command line was built here (argv: ssh) - and its Podman listings.
    commands, listings = [], []
    call = sai.call
    sai.call = lambda *args, **kw: commands.append((args, kw.get("argv"))) or call(*args, **kw)
    liveness = sai.module("liveness")
    runner = liveness.RUNNER
    monkeypatch.setattr(liveness, "RUNNER", lambda argv, **kw: listings.append(argv) or runner(argv, **kw))
    w = MainWindow(sai, check_updates=False)
    if w.tray is not None:
        w.tray.hide()
        w.tray = None
    try:
        w.show()
        w.show_page("sandboxes")
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:  # the first looks (and the start's own reads) come back
            qapp.processEvents()
            time.sleep(0.01)
        paints, before, listed = [], len(commands), len(listings)

        class Paints(QtCore.QObject):
            def eventFilter(self, obj, event):  # noqa: N802
                if event.type() == QtCore.QEvent.Type.Paint and obj is w.nav.viewport():
                    paints.append(obj)
                return False
        watcher = Paints()
        qapp.installEventFilter(watcher)
        items = w.sandboxes.table.every_item()
        try:
            deadline = time.monotonic() + IDLE
            while time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
        finally:
            qapp.removeEventFilter(watcher)
        idle = commands[before:]
        assert not [args for args, argv in idle if argv is None], f"sandbox-ai started while idle: {idle}"
        # Per minute: the host's questions every 5 s, its starts every 10 s; Podman at most every 10 s.
        assert len(idle) <= (60 / 5 + 60 / 10) * IDLE / 60 + 3, idle
        assert len(listings) - listed <= 60 / backend.PODS_CACHE_SECONDS * IDLE / 60 + 2, listings[listed:]
        assert w.pending_count == 1 and paints == [], "the navigation is not repainted at every scan of the questions"
        assert w.sandboxes.table.every_item() == items, "the Sandboxes tree is not built again at every look"
    finally:
        close(w)


def test_every_page_shows_within_a_bound(qapp, env, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from test_projects import make_window
    from sandbox_ai_app.ui import PAGES
    w = make_window(monkeypatch)
    try:
        w.resize(1200, 800)
        w.show()
        qapp.processEvents()
        slow = {}
        for _ in range(2):  # the first show of each page, and a later one
            for key, _title in PAGES:
                begin = time.monotonic()
                w.show_page(key)
                qapp.processEvents()
                took = time.monotonic() - begin
                slow[key] = max(slow.get(key, 0.0), took)
        assert max(slow.values()) < MAX_SHOW, {key: round(took, 3) for key, took in slow.items() if took >= MAX_SHOW}
        assert threading.current_thread() is threading.main_thread()
    finally:
        close(w)


def settle(qapp, seconds=0.3):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)


def test_a_closed_window_goes_entirely(qapp, env, monkeypatch):
    """CI killed the app's tests (exit 137, out of memory): every window the tests made stayed - its pages, its backend
    and the sandbox-ai modules that backend had loaded, about 15 MB each. A QObject of Python's own (the project bar's
    list of projects) had its signal connected to a lambda that referred back to its owner: held in C++, a cycle that
    Python's collector cannot see; and caches kept every backend. Now a window shut down, closed and deleted leaves
    nothing behind once the collector has run (the tests' conftest sweeps after every test)."""
    import gc
    import weakref
    from conftest import sweep_widgets
    from test_projects import make_window
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    before = set(qapp.topLevelWidgets())
    backends, objects = [], []
    for _ in range(4):
        w = make_window(monkeypatch)
        w.show()
        for key in ("sandboxes", "kits", "hosts", "credentials"):
            w.show_page(key, raise_window=False)
            qapp.processEvents()
        backends.append(weakref.ref(w.sai))
        close(w)
        del w
        widgets.ThreadCall.wait_all(30)  # what still read when it closed reports (and is let go of) first
        settle(qapp)
        sweep_widgets(before)
        gc.collect()
        objects.append(len(gc.get_objects()))
    assert [ref() for ref in backends[:-1]] == [None] * 3, "a closed window's backend is still alive"
    assert objects[-1] - objects[1] < 3000, objects
    assert not [w for w in qapp.topLevelWidgets() if w not in before and w.parentWidget() is None]


def test_the_caches_keep_no_backend_alive(env):
    import gc
    import weakref
    from sandbox_ai_app import board
    sai = backend.SandboxAI()
    board._options(sai)
    backend.option_arity(sai.launcher)
    ref = weakref.ref(sai)
    del sai
    gc.collect()
    assert ref() is None


def test_calls_reuse_their_threads_and_still_run_side_by_side(qapp, wait):
    """A page that polls (the questions every second) does not start a thread per read: a thread that finished a call
    takes the next one. Never a queue though: a call that waits (a host that hangs) holds up no other."""
    seen, results = set(), []
    for index in range(12):
        call = widgets.ThreadCall(lambda i=index: (seen.add(threading.get_ident()), i)[1])
        call.finished.connect(lambda result, error: results.append(
            (result, error, threading.current_thread() is threading.main_thread())))
        call.start()
        call.thread.join(10)
        assert not call.thread.is_alive()
        assert wait(lambda: len(results) == index + 1, 10)
    assert [r for r, _, _ in results] == list(range(12)) and all(on_gui for _, _, on_gui in results)
    assert len(seen) <= 2, f"{len(seen)} threads for 12 calls one after the other"
    release, done = threading.Event(), []
    slow = widgets.background(lambda: release.wait(30), done=lambda *r: done.append("slow"))
    widgets.background(lambda: "quick", done=lambda *r: done.append("quick"))
    assert wait(lambda: done == ["quick"], 10), "a call waited for another one"
    assert slow.thread.is_alive()
    release.set()
    assert wait(lambda: done == ["quick", "slow"], 10) and not slow.thread.is_alive()


def test_the_questions_page_does_nothing_while_nothing_changes(qapp, env, monkeypatch):
    from sandbox_ai_app import pages
    sai = backend.SandboxAI()
    page = pages.ApprovalsPage(sai, interval=0, remote_interval=0)
    try:
        shown = []
        original = page.show_all
        monkeypatch.setattr(page, "show_all", lambda now=None: shown.append(now) or original(now))
        read = []
        monkeypatch.setattr(sai, "max_scope", lambda: read.append("policy") or "always")
        for _ in range(3):
            page.poll()
        assert shown == [] and read == [], "nothing runs here: no question folder, no policy read, nothing shown"
        run = fake_run(env, "claude-abc", project(env, "p"))
        ask(run, "1-2-3", kind="net", host="example.org", port=443)
        page.poll()
        page.poll()  # an open question counts down: shown each time
        assert len(shown) == 2 and read == ["policy", "policy"] and len(page.questions) == 1
        (run / "approvals" / "1-2-3.done").write_text(json.dumps({"decision": "deny", "scope": "once"}))
        page.poll()
        page.poll()
        # (answered: listed under Refused, no longer counting down)
        assert len(shown) == 3 and not [q for _, q, _ in page.questions.values() if pages.entry_state(q) == "open"], \
            "answered: shown once, then nothing changes"
    finally:
        page.timer.stop()
        page.remote_timer.stop()


def test_a_host_where_nothing_runs_is_not_asked_for_questions(qapp, env, monkeypatch):
    from sandbox_ai_app import pages
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    try:
        asked = []
        monkeypatch.setattr(page, "read_host", lambda host: asked.append(host))
        page.set_fleet({"local": {"active": 0}, "quiet": {"active": 0}, "busy": {"active": 2}, "new": {"active": None}})
        page.hosts_listed(["busy", "new", "quiet"], None)
        assert asked == ["busy", "new"]
        asked.clear()
        page.set_fleet({"quiet": {"active": 1}})  # a start there: asked at once, and from now on
        assert asked == ["quiet"]
        page.hosts_listed(["busy", "new", "quiet"], None)
        assert asked == ["quiet", "busy", "new", "quiet"]
        asked.clear()
        page.set_fleet({"quiet": {"active": 0}})
        page.wake_hosts(["quiet"])  # the app started something there: asked at once, whatever its starts said
        assert asked == ["quiet"] and not page.quiet("quiet")
        assert page.quiet("quiet", time.monotonic() + pages.WAKE_SECONDS + 1)
        asked.clear()
        page.remote["busy"] = [backend.RemoteQuestion("busy", {"id": "1-1-1", "run": "r"})]
        page.set_fleet({"busy": {"active": 0}})
        assert not page.quiet("busy"), "a host that lists a question is asked until it lists none"
    finally:
        page.timer.stop()
        page.remote_timer.stop()


def test_in_the_tray_only_the_starts_of_quiet_hosts_are_read(qapp, env, monkeypatch):
    from sandbox_ai_app import ui
    page = ui.SandboxesPage(backend.SandboxAI(), lambda *a, **k: None)
    try:
        page.timer.stop()
        page.remote_timer.stop()
        page.remote_names = ["quiet", "busy", "unknown"]
        page.remote_seen = {"quiet": time.time(), "busy": time.time()}
        page.remote = {"quiet": [], "busy": [backend.Instance("run", "run:b", "b", state="starting")]}
        assert page.fleet()["quiet"]["active"] == 0 and page.fleet()["busy"]["active"] == 1
        assert page.fleet()["unknown"]["active"] is None
        read = []
        monkeypatch.setattr(page, "read_host", read.append)
        monkeypatch.setattr(page, "window_shown", lambda: False)
        page.remote_tick()
        assert read == ["quiet"]
    finally:
        page.close()


def test_a_row_that_wraps_is_measured_once_until_it_changes(qapp):
    """Qt asks a page's wrapping rows for their height dozens of times when the page is shown (the Terminals page:
    50 times, 20 ms): measured once per width, again when a button is hidden, shown or changes its size."""
    holder = QtWidgets.QWidget()
    flow = widgets.FlowLayout(holder)
    buttons = [QtWidgets.QPushButton(f"button number {index}") for index in range(4)]
    for button in buttons:
        flow.addWidget(button)
    holder.show()
    qapp.processEvents()
    measured = []
    original = flow._layout
    flow._layout = lambda rect, apply: measured.append(apply) or original(rect, apply)
    flow.invalidate()
    tall = flow.heightForWidth(200)
    assert [flow.heightForWidth(200) for _ in range(5)] == [tall] * 5 and measured == [False]
    for button in buttons[1:]:
        button.hide()
    assert flow.heightForWidth(200) < tall
    buttons[0].setText("a much, much, much longer text than the others had")
    assert flow.minimumSize().width() > 200
    holder.close()


def test_an_icon_is_drawn_once(qapp):
    from sandbox_ai_app import theme
    drawn = []
    original = theme._glyph_pixmap
    theme._glyphs.clear()
    try:
        theme._glyph_pixmap = lambda *a: drawn.append(a) or original(*a)
        first = theme.glyph("kits", "#123456", 16)
        assert theme.glyph("kits", "#123456", 16).cacheKey() == first.cacheKey() and len(drawn) == 1
        assert theme.glyph("kits", "#654321", 16).cacheKey() != first.cacheKey() and len(drawn) == 2
        theme.glyph("kits")  # the navigation's: two colours (selected too)
        assert len(drawn) == 4
    finally:
        theme._glyph_pixmap = original


def test_a_folders_owners_are_looked_up_once_each(monkeypatch):
    """A folder's rows asked the user and group databases for every entry (70 % of the time of the rows of 20,000
    entries: about 0.2 s, in the listing's thread but holding the interpreter): once per user:group of the listing
    now - the same rows."""
    from sandbox_ai_app import files, files_page
    uid, gid = os.getuid(), os.getgid()
    entries = [files.Entry(f"file_{i:05d}.txt", "file" if i % 7 else "dir", i * 13, 1.7e9 + i, None, 0o100644,
                           *((uid, gid) if i % 3 else (100005, 100005))) for i in range(20000)]
    ranges = [(100000, 65536)]
    expected = [files_page.owner_text(entry, ranges) for entry in entries[:6]]
    asked = []
    original = files_page.owner_text
    monkeypatch.setattr(files_page, "owner_text", lambda entry, r: asked.append((entry.uid, entry.gid)) or
                        original(entry, r))
    begin = time.monotonic()
    rows, colors = files_page.entry_rows(entries, ranges, True)
    took = time.monotonic() - begin
    assert sorted(asked) == sorted({(uid, gid), (100005, 100005)}), "one lookup per owner of the listing"
    assert [row[5] for row in rows[:6]] == expected and len(rows) == len(colors) == 20000
    assert "(a sandbox's)" in rows[0][5] and rows[1][5] == expected[1] != rows[0][5]
    assert took < 2.0, f"the rows of 20,000 entries took {took:.2f} s (here: about 0.04 s, was 0.2 s)"


def test_the_log_is_drawn_again_with_its_filter_read_once(qapp, monkeypatch):
    """Each key typed into the log's filter draws up to MAX_ENTRIES entries again: the level and the filter were read
    from their widgets for every entry (a fifth of the time of each key), once per redraw now - the same entries."""
    from sandbox_ai_app import logview
    hub = logview.hub()
    kept = hub.snapshot()
    hub.clear()
    levels = ["INFO", "DEBUG", "WARNING", "INFO", "ERROR"]
    try:
        for i in range(logview.MAX_ENTRIES):
            hub.entries.append({"time": "2026-11-11T12:00:00", "level": levels[i % 5], "where": "page",
                                "message": f"message number {i}"})
        panel = logview.LogPanel("WARNING")
        reads = []
        original = panel.filter.text
        monkeypatch.setattr(panel.filter, "text", lambda: reads.append(1) or original())
        panel.filter.setText("number 12")
        lines = panel.text.toPlainText().splitlines()
        assert lines and all("number 12" in line and ("WARNING" in line or "ERROR" in line) for line in lines)
        assert len(lines) == sum(1 for i in range(logview.MAX_ENTRIES) if str(i).startswith("12") and i % 5 in (2, 4))
        assert len(reads) <= 3, f"the filter was read {len(reads)} times for one redraw"
        begin = time.monotonic()
        for text in ("n", "nu", "num", "numb", ""):
            panel.filter.setText(text)
        took = time.monotonic() - begin
        assert took < 5.0, f"five keys took {took:.2f} s (here: about 0.08 s)"
        panel.deleteLater()
    finally:
        hub.clear()
        hub.entries.extend(kept)


def test_a_lazy_windows_first_reads_wait_for_its_first_paint(qapp, env, monkeypatch):
    """Performance round 2: the first pages' reads (in their threads, sandbox-ai's modules loaded and run there) shared
    Python with the window being made and painted for the first time - about a seventh of the time to the first
    paint. A lazy window (the app's start) holds them until it has painted itself, then they run, in their order; a
    window made at once (the tests, the self-test) holds nothing, and one closed before its paint lets them go."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    ran = []

    def read(number):
        ran.append(number)
        return number
    w = make_lazy(monkeypatch)
    try:
        assert widgets._workers.held is not None
        for number in (1, 2, 3):
            widgets.background(read, number, done=lambda result, error: None)
        deadline = time.monotonic() + 0.3
        while time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert ran == [], "a read ran before the window's first paint"
        w.resize(1200, 800)
        w.show()
        deadline = time.monotonic() + 10
        while len(ran) < 3 and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert sorted(ran) == [1, 2, 3] and widgets._workers.held is None
        widgets.background(read, 4, done=lambda result, error: None)  # from now on: at once
        deadline = time.monotonic() + 10
        while len(ran) < 4 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ran[-1] == 4
    finally:
        close(w)
    w = make_lazy(monkeypatch)
    assert widgets._workers.held is not None
    close(w)  # closed before it painted
    assert widgets._workers.held is None
    from test_projects import make_window
    eager = make_window(monkeypatch)
    try:
        assert widgets._workers.held is None
    finally:
        close(eager)


def test_a_secret_is_told_by_its_look_as_before_and_without_an_import_per_value(qapp):
    """Performance round 2: a preset catalogue asks looks_secret for each of its values (some 4,000): it imported
    state.looks_secret at every call (through PySide's import hook) and compiled its patterns from the cache - about
    13 of the catalogue's 14 ms; now once. The answers are those of the patterns as they were."""
    import re
    from sandbox_ai_app import presets, state

    def before(value):
        value = str(value)
        if re.match(r"(sk-|ghp_|gho_|github_pat_|glpat-|xox[abp]-|AKIA|ya29\.|eyJ)", value):
            return True
        return bool(re.fullmatch(r"[A-Za-z0-9_\-+/=.]{32,}", value)) and bool(re.search(r"[0-9]", value)) \
            and bool(re.search(r"[A-Za-z]", value)) and "/" not in value[:1]
    values = ["sk-abc", "ghp_x", "eyJhbGciOi", "AKIA1234", "ya29.token", "xoxb-1", "plain words here", "a" * 40,
              "a1" * 20, "/a1" + "b" * 40, "a1/" + "b" * 40, "x" * 31 + "1", "x" * 32 + "1", "", 12345, None,
              "Write a test for {path}", "--allow-pypi", "A9" * 16, "a=b+c.d-e_f" * 4 + "1"]
    for value in values:
        assert presets.looks_secret(value) == state.looks_secret(value) == before(value), value
    begin = time.perf_counter()
    for _ in range(400):
        for value in values[:10]:
            presets.looks_secret(value)
    took = time.perf_counter() - begin
    assert took < 0.5, f"4,000 looks took {took * 1000:.0f} ms (here: about 1.5 ms; before: about 10)"


def test_the_owners_of_a_hosts_starts_are_worked_out_in_one_pass(monkeypatch):
    """Performance round 1 (0.1.94): start_tree.owners asked every start what it reaches once per MCP server (a host
    with 150 starts and 300 servers: 900,000 calls, 60 ms of the Sessions page's every look - on the GUI thread);
    once per start now, the same owners."""
    from sandbox_ai_app import start_tree
    from sandbox_ai_app.backend import Instance

    def session(k):
        return Instance("session", f"session:s{k}", f"s{k}", run=f"claude-s{k}", session=f"s{k}", agent="claude",
                        started="2026-11-10T10:00:00Z", state="running",
                        record={"run": f"claude-s{k}", "mcp_servers": [f"a{k}"], "mcp": [f"b{k}", "shared"]})

    def server(name, **record):
        return Instance("mcp", f"mcp:{name}", name, run=f"mcp-{name}", mcp=name, agent="mcp",
                        started="2026-11-10T10:00:00Z", state="running", record=record)
    found = [i for k in range(150) for i in (session(k), server(f"a{k}", owner_recorded=True),
                                              server(f"b{k}", owner_recorded=True))]
    found += [server("shared", owner_recorded=True), server("old")]  # used by all (at their next start); a guess
    asked = []
    reached = start_tree.reached
    monkeypatch.setattr(start_tree, "reached", lambda i: asked.append(i.key) or reached(i))
    owned = start_tree.owners(found)
    assert len(asked) == 150, f"what a start reaches was worked out {len(asked)} times"
    assert owned["mcp:a7"] == ("session:s7", "uses") and owned["mcp:b7"] == ("session:s7", "uses")
    assert owned["mcp:shared"] == ("session:s0", "uses"), "the first start (in their order) of those that use it"
    assert owned["mcp:old"] == ("session:s0", "time")
    assert start_tree.orphans(found, owned) == []


def test_a_blocked_list_read_again_unchanged_is_not_filled_again(qapp, monkeypatch):
    """Performance round 1 (0.1.94): the Blocked list is read every 5 s while it is shown, and was filled again each
    time (300 rows: about 20 ms of the window's time, the list rebuilt under the mouse). Unchanged: the rows stay,
    the entries (their actions) are the new ones; changed: filled again."""
    from sandbox_ai_app import approvals_sections as sections

    class Header:
        runs = {"claude-a": {"run": "claude-a"}}

        def run(self):
            return "claude-a"

        def remote_target(self):  # (round 4: what lifts a refusal runs on the host of the start shown - this one's)
            return None
    entries = [{"time": f"2026-11-11T10:00:{k:02d}Z", "run": "claude-a", "kind": "network", "what": f"h{k}.org:443",
                "count": 1, "actions": ["allow-run"]} for k in range(30)]
    section = sections.BlockedSection(backend.SandboxAI(), Header())
    section.timer.stop()
    fills = []
    original = sections.fill
    monkeypatch.setattr(sections, "fill", lambda *a, **k: fills.append(1) or original(*a, **k))
    section.apply(section.generation, [dict(e) for e in entries], None)
    section.table.selectRow(2)
    items = [section.table.item(r, 3) for r in range(section.table.rowCount())]
    again = [{**e, "actions": []} for e in entries]  # the same rows; what may be done changed
    section.apply(section.generation, again, None)
    assert len(fills) == 1 and [section.table.item(r, 3) for r in range(section.table.rowCount())] == items
    assert section.selected()[0]["actions"] == [] and not section.allow_run.isEnabled(), "the new entries count"
    section.apply(section.generation, [{**entries[0], "count": 5}, *entries[1:]], None)
    assert len(fills) == 2 and section.table.item(0, 5).text() == "5"
    section.deleteLater()


def test_a_burst_of_log_entries_reaches_the_panel_at_once(qapp, monkeypatch):
    """Performance round 1 (0.1.94): every log entry went into the panel on its own - a burst of 2,000 (a page that
    reports a lot, Debug) held the window 0.3 s per panel. The entries logged before the event loop hands them on go
    together: one insertion per run of a level, one scroll; the text is the same as one by one."""
    from sandbox_ai_app import applog, logview
    monkeypatch.setattr(applog, "_listeners", [])
    monkeypatch.setattr(logview, "_hub", None)
    panel = logview.LogPanel("DEBUG")
    batches = []
    logview.hub().added.connect(lambda entries: batches.append(sum(entry.get("where") == "burst" for entry in entries)))
    levels = ["INFO", "INFO", "WARNING", "DEBUG", "ERROR"]
    for k in range(500):
        logview.hub().receive({"time": "2026-11-11T12:00:00", "level": levels[k % 5], "where": "burst",
                               "message": f"entry {k}" + ("\nsecond line" if k % 7 == 0 else "")})
    qapp.processEvents()
    assert [count for count in batches if count] == [500], batches  # (others may log meanwhile: their threads)
    text = panel.text.toPlainText()
    panel.text.clear()
    for entry in logview.hub().snapshot():
        panel.append(entry, panel.formats())
    assert panel.text.toPlainText() == text and text.count("entry ") == 500
    panel.deleteLater()


def test_the_approvals_page_reads_nothing_for_tabs_while_it_is_hidden(qapp, env, monkeypatch):
    """Performance round 1 (0.1.94): every switch of the window's tabs between projects with a sandbox running started
    a Blocked read (the newest 4 MiB of every log) and `sandbox-ai net show` (a Python start), also while the
    Approvals page was not shown. Hidden, it waits: shown, it reads the active tab's sandbox at once."""
    from sandbox_ai_app import pages
    one, two = project(env, "one"), project(env, "two")
    fake_run(env, "claude-one", one)
    fake_run(env, "claude-two", two)
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    page.blocked.timer.stop()
    deadline = time.monotonic() + 20  # (the page on its own read at once: done first)
    while (page.blocked.reading is not None or page.allowed.reading is not None) and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    calls, reads = [], []
    monkeypatch.setattr(page.sai, "call", lambda *argv, **kw: calls.append(argv[:2]) or (0, "{}", ""))
    approvals = page.sai.module("approvals")
    monkeypatch.setattr(approvals, "blocked", lambda record, runs: reads.append(record["run"]) or [])
    stack = QtWidgets.QStackedWidget()
    other = QtWidgets.QLabel("another page")
    stack.addWidget(other)
    stack.addWidget(page)
    stack.setCurrentWidget(other)
    stack.show()
    qapp.processEvents()
    try:
        for path in (one, two, one, two):
            page.set_active_tab({"kind": "project", "path": str(path)})
            qapp.processEvents()
        assert calls == [] and reads == [] and page.header.run() == "claude-two"
        stack.setCurrentWidget(page)
        deadline = time.monotonic() + 10
        while (not reads or page.blocked.reading is not None) and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert reads == ["claude-two"] and calls == [("net", "show")]
        page.set_active_tab({"kind": "project", "path": str(one)})  # shown: at once
        deadline = time.monotonic() + 10
        while len(reads) < 2 and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert reads[-1] == "claude-one" and len(calls) == 2
    finally:
        page.timer.stop()
        stack.close()
        stack.deleteLater()


def test_the_questions_rows_look_up_home_once_per_run(monkeypatch):
    """Performance round 2 (0.1.94): every open question's row and label said which sandbox asks at every scan (every
    second), and each time looked up HOME (100 open questions: a third of the page's time per scan). Made once per run
    now; another HOME or language shows at once."""
    from pathlib import Path
    from sandbox_ai_app import i18n, pages
    pages._asker.cache_clear()
    looked = []
    home = Path.home
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: looked.append(1) or home()))
    monkeypatch.setenv("HOME", "/home/someone")
    record = {"workspace": "/home/someone/project", "session": "work"}
    labels = {pages.asker("claude-a", dict(record)) for _ in range(50)}
    assert labels == {"claude-a (~/project, session work)"} and len(looked) == 1
    assert pages.asker("claude-a", {**record, "session": None}) == "claude-a (~/project)"
    assert pages.asker("claude-a", None) == "claude-a" and pages.asker("claude-a\x1b", {}) == "claude-a\\x1b"
    monkeypatch.setenv("HOME", "/home/other")
    assert pages.asker("claude-a", record) == "claude-a (/home/someone/project, session work)"
    monkeypatch.setattr(i18n, "_language", "de")
    german = i18n.tr("session {name}", name="work")
    assert german != "session work" and pages.asker("claude-a", record) == f"claude-a (/home/someone/project, {german})"


def test_a_board_step_draws_again_only_what_changed(qapp, tmp_path, monkeypatch):
    """Performance round 2 (0.1.94): every step of the board (a property, a move, Undo) filled the findings list anew,
    set the flags of every part of the palette again (each laid the whole list out and drew it again) and set the
    command line again; and a writable folder was judged twice (read and write: each resolves the path on disk).
    Now what is unchanged stays (the same list items), every folder is judged once per look, and what changed shows."""
    from pathlib import Path
    from sandbox_ai_app import board as B
    from sandbox_ai_app.board_view import BoardPage
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = BoardPage(backend.SandboxAI(), lambda *a, **k: None, lambda: {"board_grid": 20})
    try:
        for k in range(3):
            (tmp_path / f"ws{k}").mkdir()
            page.add_node("workspace", path=str(tmp_path / f"ws{k}"))
        page.add_node("limits")
        judged = []
        sensitive = B.sensitive
        monkeypatch.setattr(B, "sensitive", lambda path, launcher=None, *rest: judged.append(str(path)) or
                            sensitive(path, launcher, *rest))  # (rest: HOST, its HOME - f2a6c0b07)
        changes = []
        page.palette.model().dataChanged.connect(lambda *_: changes.append(1))
        items = [page.findings.item(r) for r in range(page.findings.count())]
        texts = [item.text() for item in items]
        preview = page.preview.toPlainText()
        limits = page.board.first("limits")
        page.set_prop(limits.id, "--memory", "4g")
        assert sorted(judged) == sorted(str(tmp_path / f"ws{k}") for k in range(3)), judged
        assert changes == [], "the palette's parts are set again only when one is taken or free again"
        assert [page.findings.item(r) for r in range(page.findings.count())] == items
        assert "--memory 4g" in page.preview.toPlainText() and page.preview.toPlainText() != preview
        page.undo.undo()
        assert page.preview.toPlainText() == preview
        assert [page.findings.item(r).text() for r in range(page.findings.count())] == texts
        page.add_node("devices")  # a part a board has once: greyed out in the palette
        assert changes, "the palette shows the part taken"
        devices = next(page.palette.item(r) for r in range(page.palette.count())
                       if page.palette.item(r).data(QtCore.Qt.ItemDataRole.UserRole) == "devices")
        assert not devices.flags() & QtCore.Qt.ItemFlag.ItemIsEnabled
        page.undo.undo()
        assert devices.flags() & QtCore.Qt.ItemFlag.ItemIsEnabled
        workspace = page.board.first("workspace")
        page.set_prop(workspace.id, "path", str(Path.home()))  # a finding more: the list is filled again
        assert any("HOME" in page.findings.item(r).text() for r in range(page.findings.count()))
    finally:
        page.deleteLater()


def test_the_hex_view_finds_the_changed_bytes_as_a_look_at_each_would():
    """Performance round 2 (0.1.94): switching the editor to hex compared every byte in Python (4 MiB: 150 ms); a
    mask now, the two XORed as numbers (pass 18) - the same offsets."""
    import random
    from sandbox_ai_app import file_editor
    rng = random.Random(5)
    original = bytes(rng.randrange(256) for _ in range(20000))
    for _ in range(30):
        data = bytearray(original)
        for _ in range(rng.randrange(0, 40)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        data = bytes(data[:rng.randrange(len(data) - 100, len(data) + 1)]) + b"x" * rng.randrange(3)
        expected = {at for at in range(min(len(data), len(original))) if data[at] != original[at]}
        assert file_editor.changed_bytes(data, original) == expected
    assert file_editor.changed_bytes(b"", original) == set()
    assert file_editor.changed_bytes(original, b"abc") == {at for at in range(3) if original[at] != b"abc"[at]}


def test_the_start_form_set_at_once_says_one_change(qapp):
    """Performance round 2 (0.1.94): the Start page's form set as a project's (every switch of the window's tabs) said
    a change per field - the preview, the warnings and the state kept were worked out again for each, every time
    looking at all fields (25 times a switch: 47 -> 31 ms a switch). One change is said now, with every field set."""
    from sandbox_ai_app import ui
    sai = backend.SandboxAI()
    form = ui.OptionsForm(sai.options())
    seen = []
    try:
        form.changed.connect(lambda: seen.append((form.values().get("--mount"), form.values().get("--no-proxy"))))
        values = {**form.values(), "--mount": ["/srv/data"], "--no-proxy": True, "--memory": "2g"}
        form.set_values(values)
        assert seen == [(["/srv/data"], True)], "one change said, with every field set already"
        assert form.labels["--no-proxy"].title.property("role") == "notice-warn"
        assert form.values()["--memory"] == "2g"
        form.set_values({**values, "--no-proxy": False})
        assert len(seen) == 2 and form.labels["--no-proxy"].title.property("role") is None
        form.widgets["--memory"].setText("3g")  # a field changed by hand: said as before
        assert len(seen) == 3 and not form.signalsBlocked()
    finally:
        form.deleteLater()


def test_a_minimised_window_reads_nothing_only_shown(qapp, monkeypatch):
    """Performance round 2 (0.1.94): a minimised window's pages count as shown (isVisible), so what a page only shows
    was read again every few seconds for nobody - the Blocked list (the newest 4 MiB of every log, every 5 s), the
    Terminals page's starts (`sandbox-ai list`, a Python start every 3 s), the Connections log, a host's timeline (SSH),
    the LLM servers' status. Minimised, their timers read nothing; back on screen, the next tick reads."""
    from sandbox_ai_app import approvals_sections as sections

    class Header:
        runs = {"claude-a": {"run": "claude-a"}}

        def run(self):
            return "claude-a"

        def records(self):
            return [("claude-a", {"run": "claude-a"})]
    window = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(window)
    section = sections.BlockedSection(backend.SandboxAI(), Header())
    section.timer.stop()
    layout.addWidget(section)
    reads = []
    monkeypatch.setattr(section, "refresh", lambda force=False: reads.append(1))
    try:
        window.show()
        qapp.processEvents()
        assert widgets.on_screen(section)
        section.timer.timeout.emit()
        assert reads == [1]
        window.showMinimized()
        qapp.processEvents()
        assert section.isVisible() and not widgets.on_screen(section), "minimised: shown, not on the screen"
        section.timer.timeout.emit()
        assert reads == [1]
        window.showNormal()
        qapp.processEvents()
        section.timer.timeout.emit()
        assert reads == [1, 1]
        window.hide()  # (in the tray)
        assert not widgets.on_screen(section)
    finally:
        window.close()
        window.deleteLater()


def test_a_boards_picture_is_drawn_once_for_each_look(qapp, monkeypatch):
    """Performance round 2 (0.1.94): every opening of the preset gallery drew every preset's picture anew (48 scenes:
    95 -> 66 ms an opening). Drawn once for each board and look: another theme, language or board is drawn anew."""
    from sandbox_ai_app import board as B, i18n, preset_gallery, theme
    monkeypatch.setattr(preset_gallery, "_thumbs", {})
    drawn = []
    draw = preset_gallery.draw_thumbnail
    monkeypatch.setattr(preset_gallery, "draw_thumbnail", lambda *a: drawn.append(1) or draw(*a))
    board = B.Board()
    board.add("agent")
    board.add("proxy")
    board.add("network")
    board.layout()
    first = preset_gallery.thumbnail(board).toImage()
    assert preset_gallery.thumbnail(board).toImage() == first and len(drawn) == 1
    assert first.pixelColor(1, 1) == QColor(theme.colors()["canvas"])
    board.add("workspace", path="{{FOLDER}}")  # another board: drawn
    preset_gallery.thumbnail(board)
    assert len(drawn) == 2
    preset_gallery.thumbnail(board, ratio=2.0)
    assert len(drawn) == 3
    monkeypatch.setattr(i18n, "_language", "de")  # its titles in German
    preset_gallery.thumbnail(board)
    assert len(drawn) == 4
    monkeypatch.setattr(theme, "colors", lambda: {**theme.data()["colors"], "canvas": "#123456"})
    other = preset_gallery.thumbnail(board).toImage()
    assert len(drawn) == 5 and other.pixelColor(1, 1) == QColor("#123456")
