"""Follow-ups of the three live stability checks of the browser (0.2.92, 2027-01-01; the user: "I start the browser in
a sandbox and after about 5 s it is simply closed again" - the app here, the session on another host). The real
window (offscreen), the real Sessions page's reads of a host through a fake ssh (test_browser_remote.Remote), the real
browser tab, its forward and its view."""
import json
import os
from pathlib import Path
import signal

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, browser_forward as BF, vnc_view as V  # noqa: E402

HOME = os.environ.get("SANDBOX_AI_HOME")
pytestmark = pytest.mark.skipif(not HOME and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

from test_browser_remote import remote  # noqa: E402,F401
from test_live_regressions_browser import (FakeDisplay, display, env, logged, no_windows_left,  # noqa: E402,F401
                                           sessions)
from test_ui import window  # noqa: E402,F401
from conftest import read_now  # noqa: E402


def host_read(remote, sandboxes, wait, entries):  # noqa: F811
    """The host's `sandbox-ai list --json` lists ENTRIES ([Instance]) from now on; the Sessions page has read it (a read
    of its own - the fake host answers its long poll at once -, not the one before)."""
    remote.listed.write_text(json.dumps([{**i.record, "name": i.name, "id": i.ident} for i in entries]))
    wanted = sorted((i.key, i.state) for i in entries)
    sandboxes.refresh_remote(["web1"])
    assert wait(lambda: sorted((i.key, i.state) for i in sandboxes.remote.get("web1") or []) == wanted, 30), \
        sandboxes.remote.get("web1")


def opened(remote, window, wait):  # noqa: F811
    instance = remote.instance()
    sandboxes = window.sandboxes
    assert wait(lambda: instance.key in sandboxes.instances, 30), "the app has read the host's starts"
    panel = sandboxes.open_browser(sandboxes.instances[instance.key])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    return instance, panel


# == 1. one bad read closes no browser tab ============================================================================

@pytest.mark.parametrize("bad", ["absent", "stopped"])
def test_one_read_of_the_host_that_does_not_list_the_start_running_closes_no_browser_tab(remote, window, wait,  # noqa: F811
                                                                                          bad):
    """Check 2027-01-01: one read of the start's host that did not list it (or listed it in a state that is not
    running) took the tab for ended - "(ended)", closed 3 s later - while the session and its browser ran on. A tab
    closes only once its end is confirmed: two reads of its own host in a row (a failed one never counts) without it
    running; the end is said in the tab before it closes."""
    instance, panel = opened(remote, window, wait)
    sandboxes, tabs = window.sandboxes, window.terminals.tabs
    host_read(remote, sandboxes, wait, [] if bad == "absent" else [remote.instance(state="stopped")])
    remote.list_it(instance)  # the host's next read lists it running again: the one before was a glitch
    sandboxes.apply(([], []), None)  # this machine's read: the tabs are judged
    assert panel.ended_at is None and tabs.tabText(tabs.indexOf(panel)) == "Browser: web", panel.status.text()
    assert wait(lambda: sandboxes.instances.get(instance.key) is not None and
                sandboxes.instances[instance.key].state == "running", 30)
    sandboxes.apply(([], []), None)
    assert wait(lambda: False, 3.6) is False
    assert tabs.indexOf(panel) >= 0 and panel.ended_at is None and panel.client.ready, panel.status.text()
    # a read that failed counts as nothing: neither its end, nor its running
    host_read(remote, sandboxes, wait, [])
    sandboxes.remote_problems["web1"] = "Connection timed out"
    sandboxes.apply(([], []), None)
    sandboxes.apply(([], []), None)
    assert panel.ended_at is None and tabs.indexOf(panel) >= 0
    del sandboxes.remote_problems["web1"]
    # its end: a read without it, then the next read of its host without it confirms it - said, then the tab goes
    first = sandboxes.remote["web1"]
    sandboxes.apply(([], []), None)
    assert panel.ended_at is None, "one read: not confirmed yet"
    assert wait(lambda: sandboxes.remote["web1"] is not first, 30), "its host is read once more"
    sandboxes.apply(([], []), None)
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web (ended)"
    assert "session ended" in panel.status.text(), panel.status.text()
    assert wait(lambda: tabs.indexOf(panel) < 0, 10)


def test_one_read_of_this_machine_that_does_not_list_a_local_start_closes_no_browser_tab(window, env, sessions,  # noqa: F811
                                                                                          display, wait):
    """The same for a start of this machine: one read without it (a registry read while its run was being written)
    closes nothing; its end is taken once two reads in a row do not list it running."""
    session = sessions()
    display(session.vnc)
    page = window.sandboxes
    read_now(page)
    panel = page.open_browser(page.instances[f"session:{session.name}"])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    tabs = window.terminals.tabs
    listed = dict(page.instances)
    page.apply(([i for k, i in listed.items() if k != f"session:{session.name}"], []), None)  # one bad read
    assert panel.ended_at is None and tabs.tabText(tabs.indexOf(panel)) == f"Browser: {session.name}"
    read_now(page)  # the next read lists it running
    assert wait(lambda: False, 3.6) is False
    assert tabs.indexOf(panel) >= 0 and panel.ended_at is None
    session.end_run()
    read_now(page)
    assert panel.ended_at is None, "one read: not yet confirmed"
    read_now(page)
    assert tabs.tabText(tabs.indexOf(panel)).endswith("(ended)") and "session ended" in panel.status.text()
    assert wait(lambda: tabs.indexOf(panel) < 0, 10)


# == 2. a dropped forward of a host's browser is made again by itself, while the host answers ========================

def test_a_hosts_dropped_forward_is_made_again_by_itself_only_while_its_host_answers(remote, window, wait,  # noqa: F811
                                                                                       monkeypatch):
    """Check s3 of 2027-01-01: the SSH forward of a host's browser dropped and stayed "ended" until Reconnect, while a
    local browser reconnects by itself. Made again by itself now - but no try is spent while the Sessions page's reads
    of that host fail (it is not reached: a try could only fail); once it answers again, the forward comes back."""
    monkeypatch.setattr(V, "FORWARD_AGAIN_MS", (300, 300, 300))
    monkeypatch.setattr(V, "FORWARD_HOST_WAIT_MS", 200)
    instance, panel = opened(remote, window, wait)
    sandboxes = window.sandboxes
    sandboxes.remote_problems["web1"] = "No route to host"
    (pid,) = remote.running()
    os.kill(pid, signal.SIGKILL)
    assert wait(lambda: "web1 does not answer" in panel.status.text(), 15), panel.status.text()
    wait(lambda: False, 1.5)
    assert len(remote.calls()) == 1 and panel.forward_tries == 0, "no try while the host does not answer"
    del sandboxes.remote_problems["web1"]
    assert wait(lambda: len(remote.calls()) == 2 and panel.link_state == V.LINK_OK and not panel.client.dead, 15), \
        panel.status.text()
    assert panel.forward_tries == 0, "connected: its tries are there again for the next drop"


# == 5. Fit on a host's browser: "did not take" only for the size asked last that was really not taken ==============

def test_fit_on_a_hosts_browser_says_did_not_take_only_of_the_last_size_really_not_taken(qapp, tmp_path, wait,
                                                                                          monkeypatch):
    """Check s1 of 2027-01-01: fast Fit resizes of a host's browser flashed "The display did not take WxH: its runtime
    did not answer" for ~5 s before the size was taken: the check started by the answer to the size before was still
    running when the next size was asked, and fired while that one's answer (ssh, a few seconds) was on its way. The
    check belongs to the size asked last: it waits for that size's answer."""
    from sandbox_ai_app import widgets
    from test_browser_frame import connected
    monkeypatch.setattr(V, "SIZE_CHECK_MS", 300)
    pending = []

    class Sai:
        def host_run(self, host, *args, timeout=120, **kw):
            raise AssertionError("run through the deferred background only")

    class Forward:
        sai, host, local, users = Sai(), "lab", tmp_path / "vnc.sock", 1

        def __getattr__(self, name):  # (check, remake, retarget, release: nothing to do in this test)
            return lambda *a, **kw: None
    monkeypatch.setattr(widgets, "background", lambda function, *a, done, **kw: pending.append(done))
    panel = connected(V.BrowserPanel("Browser: web", "/run/there/vnc.sock", kind="chromium", name="web",
                                     forward=Forward()))
    said = []
    monkeypatch.setattr(panel, "say", lambda text, *a: said.append(text))
    ok = (0, '{"ok": true}', "")
    start = len(pending)
    panel.size_there((1000, 700))
    pending[start](ok, None)  # the host took it (its view shows it a moment later)
    panel.size_there((900, 600))  # the view was made smaller meanwhile: the next size, its answer on its way
    wait(lambda: False, 0.7)
    assert not [text for text in said if "did not take" in text], said
    pending[start + 1](ok, None)
    panel.client.resize(900, 600)  # the display shows it
    wait(lambda: False, 0.7)
    assert not [text for text in said if "did not take" in text], said
    panel.size_there((800, 500))  # taken there, never shown here: said
    pending[start + 2](ok, None)
    assert wait(lambda: any("did not take 800×500" in text for text in said), 5), said
    panel.close()


# == 3. Browser right after a host's session was resumed: its browser comes up, it opens once it is there ==========

def resumed(remote, browser):  # noqa: F811
    """The host's entry of session web right after its resume: running, its options with --browser (list --json
    "browser_preset" from its start), its run not registered yet (no "run_dir") and no browser details - or, BROWSER,
    its run registered with its browser."""
    instance = remote.instance()
    record = {**instance.record, "browser_preset": {"kind": "chromium", "control": "both", "from": "start"},
              "run": "claude-5e55a0b1"}
    if browser:
        record["run_dir"] = "/home/alice/.local/state/sandbox-ai/runs/claude-5e55a0b1"
    else:
        record["browser"] = None
    return backend.Instance("session", instance.key, "web", state="running", host="web1", ident="web", record=record)


def test_browser_right_after_a_hosts_session_resumed_says_it_comes_up_and_opens_it_once_there(remote, window, wait,  # noqa: F811
                                                                                               monkeypatch):
    """Check s2 of 2027-01-01: Browser clicked right after a session on a host was resumed - the host listed it
    running, without its browser's details yet - said "This start has no browser of its own (start it with
    --browser)", wrong for a session whose options have --browser. Its options are looked at (the host's
    "browser_preset" from its start); while its browser comes up that is said, and its tab opens once it is there."""
    from sandbox_ai_app import ui_sessions_tools
    sandboxes = window.sandboxes
    told = []
    monkeypatch.setattr(ui_sessions_tools, "inform", lambda parent, title, text, **kw: told.append(text))
    said = []
    monkeypatch.setattr(sandboxes, "status_message", lambda text: said.append(str(text)))
    host_read(remote, sandboxes, wait, [resumed(remote, browser=False)])
    instance = sandboxes.instances[remote.instance().key]
    assert sandboxes.browser_why(instance) is not None and sandboxes.wants_browser(instance)
    assert sandboxes.open_browser(instance) is None
    assert told == [], told
    assert any("browser is starting" in text for text in said), said
    assert window.terminals.browsers.find(instance.key) is None
    host_read(remote, sandboxes, wait, [resumed(remote, browser=True)])  # its run is there, with its browser
    browsers = window.terminals.browsers
    assert wait(lambda: browsers.find(instance.key) is not None, 15), "its tab opens by itself"
    panel = browsers.find(instance.key)
    assert wait(lambda: panel.link_state == V.LINK_OK, 15), panel.status.text()
    assert told == [], told


def test_browser_of_a_hosts_session_whose_browser_never_comes_says_why_once_the_wait_is_over(remote, window, wait,  # noqa: F811
                                                                                              monkeypatch):
    """The wait is bounded (BROWSER_COMING_SECONDS): a browser that does not come is said then, with the reason its
    listing gives - never a tab that opens minutes later out of the blue."""
    from sandbox_ai_app import ui_sessions_tools
    monkeypatch.setattr(ui_sessions_tools, "BROWSER_COMING_SECONDS", 0.5)
    sandboxes = window.sandboxes
    said = []
    monkeypatch.setattr(sandboxes, "status_message", lambda text: said.append(str(text)))
    monkeypatch.setattr(ui_sessions_tools, "inform", lambda parent, title, text, **kw: said.append(text))
    host_read(remote, sandboxes, wait, [resumed(remote, browser=False)])
    instance = sandboxes.instances[remote.instance().key]
    sandboxes.open_browser(instance)
    assert wait(lambda: False, 0.8) is False
    host_read(remote, sandboxes, wait, [])
    assert wait(lambda: any("did not come" in text for text in said), 10), said
    assert not sandboxes.browser_waits


def test_browser_right_after_a_local_session_resumed_says_it_comes_up_and_opens_it_once_there(window, env, sessions,  # noqa: F811
                                                                                               display, wait,
                                                                                               monkeypatch):
    """The same on this machine: the session runs (its supervisor), its run is not registered yet - Browser offered
    "Restart with it" for a browser that was on its way. Said that it comes up; its tab opens once its run is there."""
    import shutil
    from sandbox_ai_app import ui_sessions_tools
    session = sessions()
    shutil.rmtree(session.run_dir)  # (its run not registered yet)
    page = window.sandboxes
    told, said = [], []
    monkeypatch.setattr(ui_sessions_tools, "inform", lambda parent, title, text, **kw: told.append(text))
    monkeypatch.setattr(page, "status_message", lambda text: said.append(str(text)))
    read_now(page)
    instance = page.instances[f"session:{session.name}"]
    assert instance.state == "running" and not instance.run
    assert page.open_browser(instance) is None and told == [], told
    assert any("browser is starting" in text for text in said), said
    (session.run_dir / "approvals").mkdir(parents=True)  # its run registers, with its browser
    (session.run_dir / "run.json").write_text(json.dumps(session.record))
    display(session.vnc)
    browsers = window.terminals.browsers
    assert wait(lambda: (read_now(page), browsers.find(f"session:{session.name}"))[1] is not None, 15), told
    panel = browsers.find(f"session:{session.name}")
    assert wait(lambda: panel.link_state == V.LINK_OK, 15), panel.status.text()
    assert told == []


# == 4. an orphaned session's browser can be opened again ============================================================

def test_the_browser_of_an_orphaned_hosts_session_opens_again_after_its_tab_was_closed(remote, window, wait):  # noqa: F811
    """Check s3 of 2027-01-01: a session on a host lost its launcher (orphaned: its pod and its browser ran on); its
    browser tab stayed - but once closed it could not be opened again: the host's listing had no browser for an
    orphaned start, and the app took an orphaned start for one that does not run. The listing names it while its
    browser's container runs (sandbox side: starts.orphan_browser); the app opens it."""
    sandboxes = window.sandboxes
    host_read(remote, sandboxes, wait, [remote.instance(state="orphaned")])
    instance = sandboxes.instances[remote.instance().key]
    assert sandboxes.browser_why(instance) is None, sandboxes.browser_why(instance)
    panel = sandboxes.open_browser(instance)
    assert panel is not None and wait(lambda: panel.link_state == V.LINK_OK, 15), panel.status.text()
    browsers = window.terminals.browsers
    browsers.close(panel)
    assert browsers.find(instance.key) is None
    panel = sandboxes.open_browser(sandboxes.instances[instance.key])  # opened again
    assert panel is not None and wait(lambda: panel.link_state == V.LINK_OK, 15), panel.status.text()


def test_the_browser_of_an_orphaned_session_of_this_machine_opens_again(window, env, sessions, display, wait,  # noqa: F811
                                                                         monkeypatch):
    """The same on this machine (remote parity): the session's supervisor and its launcher are gone, its pod runs on
    with its browser's container (Podman faked: FAKE_PODMAN_ORPHAN) - its read names its browser, the app opens it;
    once its browser's container ended, it is no longer offered."""
    session = sessions()
    pod = f"agent-session-{session.name}"
    session.supervisor.kill()
    session.supervisor.wait()
    data_file = Path(os.environ["XDG_STATE_HOME"]) / "sandbox-ai" / "sessions" / session.name \
        / "session.json"
    data = json.loads(data_file.read_text())
    data.update({"run": session.run, "pod": pod})
    data_file.write_text(json.dumps(data))
    ns = os.readlink("/proc/self/ns/pid")
    session.record.update({"pid": 2 ** 22 + 7, "pid_ns": ns, "start": session.name})  # its launcher is gone
    (session.run_dir / "run.json").write_text(json.dumps(session.record))
    container = session.record["browser"]["container"]
    scenario = env / "pods.json"
    scenario.write_text(json.dumps({"pods": {pod: {"labels": {}, "containers": [
        {"Id": "1nfra", "State": "running", "infra": True},
        {"Id": "a9e47", "State": "running", "Names": f"{pod}-agent"},
        {"Id": "b40e5", "State": "running", "Names": container}]}}}))
    monkeypatch.setenv("FAKE_PODMAN_ORPHAN", str(scenario))
    display(session.vnc)
    page = window.sandboxes
    page.sai.forget_pods()
    read_now(page)
    instance = page.instances[f"session:{session.name}"]
    assert instance.state == "orphaned", instance.state
    assert page.browser_why(instance) is None, page.browser_why(instance)
    panel = page.open_browser(instance)
    assert panel is not None and wait(lambda: panel.link_state == V.LINK_OK, 15), panel.status.text()
    window.terminals.browsers.close(panel)
    gone = json.loads(scenario.read_text())
    gone["pods"][pod]["containers"][2]["State"] = "exited"  # its browser's container ended
    scenario.write_text(json.dumps(gone))
    page.sai.forget_pods()  # (the pod listing is kept a moment: an action's look asks afresh)
    read_now(page)
    instance = page.instances[f"session:{session.name}"]
    assert instance.state == "orphaned" and V.browser_record(instance) is None


def test_a_host_that_says_the_start_was_stopped_after_it_started_closes_its_tab_at_once(remote, window, wait):  # noqa: F811
    """Its host says explicitly that the start ended: listed stopped, the end of its run ("ended", its exit record)
    after the run the tab showed ("started") - one read is enough then (a stop from Sessions closes its tab in 3 s,
    not after the host's next long poll). An exit record older than that run (of a run before) confirms nothing."""
    sandboxes, tabs = window.sandboxes, window.terminals.tabs

    def listed(state, **fields):
        instance = remote.instance(state=state)
        instance.record.update(fields)
        return instance
    host_read(remote, sandboxes, wait, [listed("running", started="2027-01-01T17:45:19Z")])
    instance = sandboxes.instances[remote.instance().key]
    panel = sandboxes.open_browser(instance)
    assert wait(lambda: panel.link_state == V.LINK_OK, 15), panel.status.text()
    host_read(remote, sandboxes, wait, [listed("stopped", started="2027-01-01T17:45:19Z", ended="2027-01-01T17:44:26Z")])
    remote.list_it(listed("running", started="2027-01-01T17:45:19Z"))
    sandboxes.apply(([], []), None)
    assert panel.ended_at is None, "an end before the run it shows: not its end"
    assert wait(lambda: sandboxes.instances[instance.key].state == "running", 30)
    sandboxes.apply(([], []), None)
    host_read(remote, sandboxes, wait, [listed("stopped", started="2027-01-01T17:45:19Z", ended="2027-01-01T17:52:03Z")])
    sandboxes.apply(([], []), None)
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web (ended)" and "session ended" in panel.status.text()
    assert wait(lambda: tabs.indexOf(panel) < 0, 10)
