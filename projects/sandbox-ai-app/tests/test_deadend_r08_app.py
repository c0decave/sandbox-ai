"""Dead-end round R08 (0.2.90 gate, app pages B): what a page or window there said with nothing to press now offers
its fix in place - each test drives the real widget offscreen."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import device_window, security_mode, widgets  # noqa: E402
from test_approvals_allowed_tree import EVERYTHING, show  # noqa: E402
from test_approvals_blocked import env, page  # noqa: E402,F401  (the Approvals page and its fake runs)
from test_live_mcp_ui import sai, ui  # noqa: E402,F401  (the Sessions page against a recording sandbox-ai)
import json  # noqa: E402


def click(button):
    """A click of the mouse (a fix offered on a click takes the mouse's, not clicked())."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


class FakeTab:
    """A terminal tab of the Terminals page: its command and whether it still runs."""
    def __init__(self, page, running=False):
        self.argv, self.running, self.page = ["sandbox-ai", "login", "codex"], running, page

    def terminals_page(self):
        return self.page


class FakePage:
    def __init__(self):
        self.restarted = []

    def restart(self, view):
        self.restarted.append(view)
        return True


def window_for(tab):
    return device_window.DeviceCodeWindow("https://auth.openai.com/codex/device", "ABCD-12345", "codex", target=tab,
                                          opener=lambda url: True)


@pytest.mark.parametrize("end", ["failed", "expired"])
def test_a_device_sign_in_that_failed_or_expired_offers_to_sign_in_again(qapp, end):
    """Was: "The code has expired (15 minutes): start the sign-in again." / "The login in the terminal ended (exit
    status 1)." with Copy greyed and nothing to press - the human had to find the tab and restart it there."""
    page = FakePage()
    tab = FakeTab(page)
    window = window_for(tab)
    try:
        window.show()
        assert window.again_button.isHidden(), "nothing to do again while the sign-in goes on"
        window.login_ended(1) if end == "failed" else window.expired()
        assert window.again_button.isVisibleTo(window) and window.again_button.isEnabled()
        assert "start the sign-in again" not in window.state.text()
        window.again_button.click()
        assert page.restarted == [tab], "the tab's own sign-in runs again in its place"
        assert not window.isVisible(), "the new sign-in brings its own code"
    finally:
        device_window.close_all()


def test_sign_in_again_of_a_tab_that_still_runs_waits_for_its_end(qapp):
    """An expired code while the terminal's sign-in still runs: no second sign-in beside it - the button comes when
    it has ended (Codex ends it itself)."""
    page = FakePage()
    tab = FakeTab(page, running=True)
    window = window_for(tab)
    try:
        window.show()
        window.expired()
        assert window.again_button.isHidden()
        tab.running = False
        window.login_ended(1)
        assert window.again_button.isVisibleTo(window)
    finally:
        device_window.close_all()


def test_a_successful_sign_in_offers_nothing_again(qapp):
    page = FakePage()
    window = window_for(FakeTab(page))
    window.show()
    window.login_ended(0)
    assert not window.isVisible() and page.restarted == []



# -- Approvals › What it may reach: Allow everything… where the run's strict security mode refuses it

@pytest.mark.parametrize("mode", [{"name": "high", "approval_scope": "run"},
                                  {"name": "paranoid", "refuses": ["--allow", "--dns", "--allow-host"]}])
def test_allow_everything_in_a_strict_mode_offers_the_laxer_mode_then_allows(env, qapp, page, wait, monkeypatch,
                                                                            mode):
    """Was a greyed button whose tooltip said "start it again with a laxer mode" (audit A9, left in test_r3's LATER):
    a click now asks for the laxer mode, changes it on the run's host as the Sessions page's menu does
    (security_mode.change: its plan, its question, a restart where needed) and then asks Allow everything."""
    called = show(env, page, wait, monkeypatch, {"https": []}, mode=mode)
    button = page.allowed.everything
    assert button.isEnabled() and button.property("fix"), "a click offers the fix: never a dead grey"
    assert "laxer mode" not in button.toolTip() or "start it again" not in button.toolTip()
    changed = []

    def change(parent, sai, instance, chosen, restart=False, done=None, resumed=False):
        changed.append((instance.host, security_mode.run_of(instance), chosen))
        run_json = env / "runtime" / "sandbox-ai" / "runs" / "opencode-1" / "run.json"
        record = json.loads(run_json.read_text())
        record["mode"] = {"name": chosen, "refuses": []}
        run_json.write_text(json.dumps(record))
        page.poll()
        done({"mode": chosen})
    monkeypatch.setattr(security_mode, "change", change)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "medium")
    click(button)
    assert wait(lambda: changed, 10)
    assert any("refuses opening everything. Change it to a laxer mode first?" in text
               for _title, text, _ in widgets.SHOWN), widgets.SHOWN
    assert changed == [("local", ("opencode-1", "local"), "medium")]
    assert wait(lambda: EVERYTHING in called, 20), "then Allow everything, asked as always"


def test_declining_the_laxer_mode_changes_nothing(env, qapp, page, wait, monkeypatch):
    called = show(env, page, wait, monkeypatch, {"https": []}, mode={"name": "high"})
    changed = []
    monkeypatch.setattr(security_mode, "change", lambda *a, **k: changed.append(a))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    click(page.allowed.everything)
    assert wait(lambda: widgets.SHOWN, 10)
    assert changed == [] and not any(argv[:2] == ["net", "allow"] for argv in called)


# -- Images: a refusal whose fix block is longer than what the page keeps of it

LONG_BLOCK = ("sandbox-ai images: podman is not installed here\n"
              "What fixes it (copy these lines), then run it again:\n"
              "  sudo zypper --non-interactive install podman catatonit fuse-overlayfs slirp4netns\n"
              "Or run it again with --fix: sandbox-ai does it first, without asking.\n"
              "podman, catatonit, fuse-overlayfs, slirp4netns are not installed on this host: not done for you - it "
              "needs root: on a terminal sandbox-ai asks first, then runs it (sudo asks for the password itself)")


@pytest.mark.parametrize("read", ["images_listed", "packages_listed", "extension_shown", "user_images_listed"])
def test_the_images_page_keeps_the_fix_of_a_long_refusal(qapp, read):
    """Was: the page kept the last 300 characters of what sandbox-ai said - the head of its fix block cut off, the
    status line said "not done for you - it needs root" with nothing to press (a host whose package command is longer
    than Debian's: zypper, several packages). Now the block stays whole: "Run in a terminal…" beside the line."""
    from sandbox_ai_app import backend
    from sandbox_ai_app.images_page import ImagesPage
    assert len(LONG_BLOCK) > 300
    page = ImagesPage(backend.SandboxAI(), lambda *a, **kw: None)
    try:
        page.show()
        handler = getattr(page, read)
        if read == "packages_listed":
            page.package_target = getattr(page, "package_target", None)
        handler(1, "", LONG_BLOCK)
        labels = [label for label in page.findChildren(widgets.NoticeLabel)
                  if getattr(label, "said_block", None) is not None]
        assert labels, [label.text() for label in page.findChildren(widgets.NoticeLabel) if label.text()]
        shown = labels[0].text()
        assert "copy these lines" not in shown and "not installed here" in shown
        assert labels[0].fix_entry()[0] == "Run in a terminal…"
    finally:
        page.close()
        page.deleteLater()


# -- Tor of a start: a tor that does not answer, a container of an older sandbox-ai, a paused start

DOWN = {"ok": True, "state": "down", "version": "", "bootstrap": {"percent": 0}, "circuits_built": 0, "streams": 0,
        "traffic": {}, "warnings": [], "problem": {"code": "unreachable", "error": "tor's control socket does not answer"}}


@pytest.fixture
def tor(monkeypatch):
    from sandbox_ai_app import tor_view as T
    from test_tor_view import FakeSai, synchronous  # noqa: F401
    def now(function, *args, done, **kw):
        try:
            result = function(*args)
        except Exception as exc:  # noqa: BLE001
            done(None, exc)
            return
        done(result, None)
    monkeypatch.setattr(T, "background", now)
    T.LAST.clear()
    yield T, FakeSai
    for window in list(T.WINDOWS.values()):
        window.close()
    T.WINDOWS.clear()


@pytest.mark.parametrize("answer", ["down", "old-container"])
def test_a_tor_that_does_not_answer_offers_the_starts_restart(qapp, tor, monkeypatch, answer):
    """Was: "Tor does not answer: …" (or sandbox-ai's "restart the start (sandbox-ai resume START --restart)") with
    New circuits greyed and nothing to press. Now Restart web… beside it: the Sessions page's restart, asked first."""
    from sandbox_ai_app import backend, restart_question
    T, FakeSai = tor
    said = DOWN if answer == "down" else backend.AgentsRefused(
        "the Tor container of this start is from an older sandbox-ai: it cannot be asked yet; restart the start "
        "(sandbox-ai resume web --restart) for its Tor status", "old-container")
    restarted = []
    monkeypatch.setattr(restart_question, "restart_now", lambda page, sai, host, name, ask=None:
                        restarted.append((host, name)) or True)
    window = T.open_window(None, FakeSai(said), "nas", "web", "web")
    window.show()
    entry = window.head.fix_entry()
    assert entry is not None and entry[0] == "Restart web…", window.head.text()
    entry[1]()
    assert restarted == [("nas", "web")]


def test_the_tor_of_a_paused_start_offers_its_resume(qapp, tor, monkeypatch):
    from sandbox_ai_app import backend, live_fixes
    T, FakeSai = tor
    resumed = []
    monkeypatch.setattr(live_fixes, "resume_then", lambda page, sai, host, name, again, title, said:
                        resumed.append((host, name)) or True)
    window = T.open_window(None, FakeSai(backend.AgentsRefused(
        "web is paused: resume it first (sandbox-ai resume web), then ask its Tor", "paused")), "local", "web", "web")
    window.show()
    entry = window.head.fix_entry()
    assert entry is not None and entry[0] == "Resume web…", window.head.text()
    entry[1]()
    assert resumed == [("local", "web")]


def test_a_tor_that_works_offers_nothing(qapp, tor):
    T, FakeSai = tor
    window = T.open_window(None, FakeSai(), "local", "web", "web")
    window.show()
    assert window.head.fix_entry() is None


# -- Sessions › Remove a service…: a service of the start itself

def test_remove_a_service_of_the_start_offers_its_restart_without_it(qapp, monkeypatch, ui, sai):
    """Was: "No service was added to api while it runs (a service of its start ends with it)." - the start's own
    service could not be chosen at all. Now it is listed; sandbox-ai there answers with the restart without it (code
    restart, its words: tests/test_deadend_r08.py), and that is the one restart question, then the tab."""
    import test_service_live_app as S
    monkeypatch.setattr(S.SL, "ask_first", ui.ask_first)
    monkeypatch.setattr(S.SL, "background", S.at_once)
    instance = S.session(host="ct1", services=[{"name": "cache"}])
    page = S.page_on(ui, sai, monkeypatch, instance)
    tabs = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: tabs.append(argv))
    monkeypatch.setattr(sai, "host_terminal", lambda host, *words: ["ssh", host, "sandbox-ai", *words])
    words = ["resume", "api", "--restart", "--drop-option", "service=cache:image=redis"]
    sai.answers[("service", "remove")] = S.answer({"ok": False, "code": "restart", "restart": words,
                                                   "error": "the service cache is one of api's start: it ends with the "
                                                            "start, or with a restart without it"}, 1)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "cache")
    widgets.SHOWN.clear()
    page.remove_service()
    assert S.ran(sai, "ct1", "service", "remove") == ("ct1", "service", "remove", "--json", "--", "api", "cache")
    assert ui.asked and ui.asked[-1][0] == "start-restart"
    assert tabs and tabs[-1][:2] == ["ssh", "ct1"] and tabs[-1][-5:] == words, "on the session's host"


# -- a running start's devices (live_devices: the Board's "devices now" part)

def test_a_device_add_refused_with_its_fix_offers_it_and_adds_again(qapp, monkeypatch):
    """Was: the add's --json refusal said as it came - its JSON text in a warning - and nothing offered (the Sessions
    page's Add device did offer it: device_done). Now the same: what fixes it asked once on the run's host, then the
    add again; a refusal without a fix in words, never JSON."""
    from sandbox_ai_app import live_devices as LD, live_fixes

    class Sai:
        def __init__(self):
            self.added = []

        def add_device(self, run, value, host="local"):
            self.added.append((run, value, host))
            return 1, json.dumps({"ok": False, "code": "paused", "error": "web is paused: resume it first "
                                  "(sandbox-ai resume web)", "refused": "web is paused", "resume": "web"}), ""

    sai = Sai()
    monkeypatch.setattr(LD.LiveDevices, "reload", lambda self, refresh=False: None)
    monkeypatch.setattr(widgets, "background", lambda function, *a, done, **k: done(function(), None))
    offered = []
    monkeypatch.setattr(live_fixes, "handled", lambda page, sai_, host, refused, again, title, start=None:
                        offered.append((host, refused.code, again)) or True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    part = LD.LiveDevices(sai, "web", "ct1", poll=False)
    part.picker.setEditText("/dev/ttyUSB0")
    part.add_now()
    assert sai.added == [("web", "/dev/ttyUSB0", "ct1")]
    assert offered and offered[0][:2] == ("ct1", "paused"), widgets.SHOWN
    offered[0][2]()  # (resumed: the add once more, not asked again)
    assert sai.added[-1] == ("web", "/dev/ttyUSB0", "ct1") and len(sai.added) == 2
    monkeypatch.setattr(live_fixes, "handled", lambda *a, **k: False)
    widgets.SHOWN.clear()
    part.add_now()
    assert widgets.SHOWN and not any('"ok"' in text for _t, text, _d in widgets.SHOWN), widgets.SHOWN


# -- a warning with sandbox-ai's one text for a paused start (fixes.paused_refusal) --

@pytest.mark.parametrize("said", [
    "sandbox-ai bridge: web1 is paused: resume it first (sandbox-ai resume web1), then add the bridge",
    "sandbox-ai devices: web1 is paused: resume it first (sandbox-ai resume web1)",
    "sandbox-ai net: the sandbox is paused: resume it first (sandbox-ai resume web1), then change it"])
def test_a_warning_that_a_start_is_paused_is_the_resume_question(qapp, monkeypatch, said):
    """Was: only "the sandbox is paused: resume it first (sandbox-ai resume NAME)" (net's words) became the resume's
    question; every other command says "NAME is paused: resume it first (sandbox-ai resume NAME), then …"
    (fixes.paused_refusal: bridges, devices, attach, kits, Tor, secrets, mode) - and that warning showed the command
    to type. Now each is the question "Resume NAME … and go on?", then what failed again."""
    from PySide6.QtWidgets import QWidget
    from sandbox_ai_app import backend, live_fixes, unlock_offer
    holder = QWidget()
    holder.sai = backend.SandboxAI()
    asked = []
    monkeypatch.setattr(live_fixes, "resume_then", lambda page, sai, host, name, again, title, text:
                        asked.append((host, name, text)) or True)
    again = []
    assert live_fixes.paused_at_once(holder, said, lambda: again.append(1), "ct1")
    for _ in range(5):
        qapp.processEvents()
    assert asked and asked[0][:2] == ("ct1", "web1")
    assert "sandbox-ai resume" not in asked[0][2] and "paused" in asked[0][2], asked


def test_a_status_line_that_a_start_is_paused_has_its_resume_beside_it(qapp, monkeypatch):
    """Was: a page's line ("Cannot read what the run decides: web1 is paused: resume it first (sandbox-ai resume
    web1)", the Certificates window, DNS lists, a host's status) said the command; only a warning box offered it."""
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from sandbox_ai_app import backend, live_fixes
    holder = QWidget()
    holder.sai = backend.SandboxAI()
    QVBoxLayout(holder)
    line = widgets.plain_label("")
    holder.layout().addWidget(line)
    holder.show()
    asked = []
    monkeypatch.setattr(live_fixes, "resume_then", lambda page, sai, host, name, again, title, text:
                        asked.append((host, name)) or True)
    widgets.set_notice(line, "Cannot read what the run decides: web1 is paused: resume it first (sandbox-ai resume "
                             "web1)", "error")
    entry = line.fix_entry()
    assert entry is not None and entry[0] == "Resume web1…", line.text()
    entry[1]()
    assert asked == [("local", "web1")]
    widgets.set_notice(line, "3 rules")
    assert line.fix_entry() is None


# -- Activity › Workspace review: a change without a before-state

def test_restore_without_a_before_state_opens_the_starts_checkpoints(qapp, monkeypatch):
    """Was: Restore… greyed, "No before-state recorded: …. Keep it, or restore the start's checkpoint" and in the
    details "(Sessions › Checkpoints…)" - somewhere else to go. Now a click on Restore… opens the checkpoints of that
    run on the review's host (the window that restores them after a preview)."""
    import test_trust_views as TV
    from sandbox_ai_app import checkpoints_dialog, trust_views
    monkeypatch.setattr(trust_views, "background", TV.at_once)
    opened = []

    class Dialog:
        def __init__(self, parent, sai, name, host="local", running=False, owner=None, state=None):
            opened.append((name, host, state))

        def exec(self):
            return 0

        def deleteLater(self):
            pass
    monkeypatch.setattr(checkpoints_dialog, "CheckpointsDialog", Dialog)
    view = trust_views.WorkspaceReviewView(TV.FakeSai())
    view.set_host("ct1")
    view.refresh()
    TV.select(view.tree, 3, "/work/.claude/blob.bin")
    button = view.restore_button
    assert button.property("fix") and "No before-state recorded" in button.toolTip()
    assert "Sessions ›" not in view.detail.toPlainText()
    click(button)
    for _ in range(5):
        qapp.processEvents()
    assert opened == [("claude-1a2b3c4d", "ct1", None)]
