"""The low findings of dead-end audit r4: a status line's own words that say the secrets are locked or the disk is
full carry Unlock… / Free space… (P15), and what follows in this file."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import storage_view, unlock_offer, widgets  # noqa: E402
from test_r3_fix_kinds import page  # noqa: E402,F401 - the fixture

LOCKED = "the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock"


# -- P15: a status line that says it itself ----------------------------------------------------------------------------

def test_a_status_line_whose_own_words_say_locked_has_unlock_then_the_pages_read(page, monkeypatch):  # noqa: F811
    asked, read = [], []
    monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai, host, then=None, note=None:
                        asked.append(host) or then())
    page.refresh = lambda: read.append(1)
    page.status.setText(f"Could not read the keys: {LOCKED}")
    own = page.status.__dict__.get("own_fix")
    assert own is not None and not own.isHidden() and own.text() == "Unlock…"
    own.click()
    assert asked == ["lab"] and read == [1], "the page's host, then its read again"
    page.status.setText("Reading…")
    assert own.isHidden()


def test_a_status_line_whose_own_words_say_the_disk_is_full_has_free_space(page, monkeypatch):  # noqa: F811
    opened = []
    monkeypatch.setattr(storage_view, "open_dialog", lambda parent, sai, host="local", **kw:
                        opened.append(host) or None)
    page.status.setText("Not saved: write error: No space left on device")
    own = page.status.__dict__.get("own_fix")
    assert own is not None and not own.isHidden() and own.text() == "Free space on lab…"
    own.click()
    assert opened == ["lab"]


def test_a_status_line_that_names_another_hosts_store_unlocks_that_one(page, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai, host, then=None, note=None: asked.append(host))
    page.status.setText("Not sent: the secrets are locked on this machine (sandbox-ai secrets unlock)")
    page.status.__dict__["own_fix"].click()
    assert asked == ["local"]


def test_a_label_that_has_its_own_unlock_button_gets_no_second_one(page):  # noqa: F811
    page.status.own_words_fix = False
    page.status.setText(f"Could not read the keys: {LOCKED}")
    own = page.status.__dict__.get("own_fix")
    assert own is None or own.isHidden()


def test_a_page_with_its_own_unlock_button_gets_no_second_one(page):  # noqa: F811
    button = unlock_offer.UnlockButton(page, lambda: None, parent=page)
    page.layout().addWidget(button)
    button.show_for(LOCKED)  # (the page's own Unlock… is shown for what it says)
    page.status.setText(f"Could not read the keys: {LOCKED}")
    own = page.status.__dict__.get("own_fix")
    assert not button.isHidden() and (own is None or own.isHidden())
    # (a page's Unlock… that is not shown - it is for another of its lines - leaves the line its own: audit r6 F8,
    # test_r6_text_windows; one Unlock… to press either way)
    button.show_for("")
    page.status.setText(f"Could not read the servers: {LOCKED}")
    own = page.status.__dict__.get("own_fix")
    assert button.isHidden() and own is not None and not own.isHidden()


# -- P17: Kits › Use in the current project… without a project ---------------------------------------------------------

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from test_kits_page import fake, project, select_kit  # noqa: E402,F401 - the fixtures
from test_ui import env, window  # noqa: E402,F401


def test_use_in_the_current_project_without_one_opens_the_chooser_and_goes_on(fake, env, monkeypatch, wait):  # noqa: F811
    page = fake.kits
    select_kit(page, "builtin", "egm")
    button = page.use_button
    assert button.isEnabled() and widgets.fix_of(button) is not None, "never greyed with a pointer to the + above the page"
    assert "the + above" not in button.toolTip()
    chosen, used = [], []
    folder = project(env, "p")
    monkeypatch.setattr(fake, "choose_project_folder", lambda: chosen.append(1) or fake.set_project(folder))
    monkeypatch.setattr(fake.board, "enable_kit", lambda directory, name: used.append((directory, name)) or True)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(lambda: used, 10), "the project chosen, the kit is used in it"
    assert chosen == [1] and used[0][1] == "egm" and used[0][0] == fake.project


def test_no_project_chosen_in_the_chooser_uses_nothing(fake, monkeypatch):  # noqa: F811
    used = []
    monkeypatch.setattr(fake, "choose_project_folder", lambda: False)
    monkeypatch.setattr(fake.board, "enable_kit", lambda directory, name: used.append(name) or True)
    assert fake.enable_kit("egm") is False and used == []
    assert not any("the + above" in str(shown) for shown in widgets.SHOWN)


# -- P13: a host that is not reachable ---------------------------------------------------------------------------------

from sandbox_ai_app import ssh_offer  # noqa: E402

HINT = " (SSH: is the key in ~/.ssh/authorized_keys there, and the host reachable?)"
REFUSED = "ssh: connect to host 192.0.2.10 port 22: Connection refused" + HINT


def test_an_unreachable_host_is_an_ssh_failure_with_a_fix_from_here():
    assert ssh_offer.problem_of(REFUSED, ran_on="lab") == ("lab", "unreachable")
    assert ssh_offer.problem_of("ssh: Could not resolve hostname lab.example: Name or service not known",
                                ran_on="lab") == ("lab", "unreachable")
    assert ssh_offer.problem_of("exit status 1" + HINT, ran_on="lab") == ("lab", "unreachable")
    assert ssh_offer.problem_of(REFUSED) is None and ssh_offer.problem_of(REFUSED, ran_on="local") is None
    assert ssh_offer.problem_of("the LLM server refused: Connection refused", ran_on="lab") is None, "no ssh words"
    assert ssh_offer.problem_of("Permission denied (publickey)." + HINT, ran_on="lab") == ("lab", "key-refused")
    assert "lab" in ssh_offer.fix_label("lab", "unreachable") and "lab" in ssh_offer.title("lab", "unreachable")


def test_a_status_line_of_an_unreachable_host_has_its_button(page):  # noqa: F811
    page.status.setText(f"Could not list the images: {REFUSED}")
    fix = page.status.__dict__.get("ssh_fix")
    assert fix is not None and not fix.isHidden() and fix.text() == ssh_offer.fix_label("lab", "unreachable")


def test_the_fix_tests_the_host_again_and_goes_on_once_it_answers(page, monkeypatch):  # noqa: F811
    monkeypatch.setattr(widgets, "background", lambda function, *args, done, **kw: done(function(*args), None))
    answers = [{"error": "ssh: connect to host 192.0.2.10 port 22: Connection refused"}, {"version": "0.2.87"}]
    tested, again = [], []
    page.sai.host_test = lambda name: tested.append(name) or answers.pop(0)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "again", raising=False)
    ssh_offer.offer(page, page.sai, "lab", "unreachable", lambda: again.append(1))
    assert tested == ["lab", "lab"] and again == [1], "asked once with what it said, tried again, then what failed"
    asked = [str(text) for _title, text, *_ in widgets.SHOWN]
    assert any("Connection refused" in text and "admin@192.0.2.10" in text for text in asked), asked


def test_the_fix_leads_to_the_hosts_page_where_its_address_changes(page, monkeypatch):  # noqa: F811
    monkeypatch.setattr(widgets, "background", lambda function, *args, done, **kw: done(function(*args), None))
    page.sai.host_test = lambda name: {"error": "ssh: connect to host 192.0.2.10 port 22: Connection timed out"}
    shown, again = [], []
    page.show_host_on_page = lambda name: shown.append(name)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "hosts", raising=False)
    ssh_offer.offer(page, page.sai, "lab", "unreachable", lambda: again.append(1))
    assert shown == ["lab"] and again == []


def test_what_a_host_printed_before_ssh_failed_has_line_breaks_never_x0d():
    from sandbox_ai_app import backend
    sai = backend.SandboxAI.__new__(backend.SandboxAI)
    sai.module = lambda name: type("Hosts", (), {"ssh_failure": staticmethod(lambda *a: (None, "x"))})
    status, out, err = sai.ssh_clean("lab", (255, "a\r\nb\rc", "d\r\ne"))
    assert (out, err) == ("a\nb\nc", "d\ne")
    assert sai.ssh_clean("lab", (0, "a\r\n", "")) == (0, "a\r\n", ""), "a command that ran: as it printed"


# -- P18: commands named in notices and reasons ------------------------------------------------------------------------

def test_a_pin_without_its_project_asks_for_the_folder_and_goes_on(qapp, monkeypatch):
    from sandbox_ai_app import remote_chooser, trust_views
    from test_trust_views import FakeSai, at_once, select
    monkeypatch.setattr(trust_views, "background", at_once)
    monkeypatch.setattr(trust_views, "ask_first", lambda *a, **kw: True)
    chosen = []
    monkeypatch.setattr(remote_chooser, "choose_folder", lambda parent, host, title, key="folder", start="", sai=None:
                        chosen.append(host) or "/srv/old")
    sai = FakeSai()
    view = trust_views.McpPinsView(sai)
    view.refresh()
    select(view.tree, 1, "old")
    for button in (view.show_button, view.forget_button):
        assert button.isEnabled() and widgets.fix_of(button) is not None, button.text()
        assert "--project" not in button.toolTip() and "sandbox-ai mcp tools" not in button.toolTip()
    widgets.fix_of(view.forget_button)()
    assert chosen == ["local"] and ("change", "/srv/old", "old", "forget", "local") in sai.calls
    widgets.fix_of(view.show_button)()
    assert ("pin", "/srv/old", "old", "local") in sai.calls
    view.deleteLater()


def test_no_notice_names_a_command_to_type_for_what_the_app_does():
    from pathlib import Path
    app = Path(widgets.__file__).parent
    for name, words in (("stop_keep.py", "sandbox-ai wizard trust"), ("agents_live_view.py", "sandbox-ai delete {session}"),
                        ("monitor_page.py", "sandbox-ai spend limit set"), ("trust_views.py", "--project DIR")):
        assert words not in (app / name).read_text(), f"{name} still names {words}"


def test_a_run_without_a_budget_gets_its_limit_from_the_monitor(qapp, monkeypatch):
    from sandbox_ai_app import monitor_page
    from test_usage_bars_app import MonitorPage
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "month", raising=False)
    monkeypatch.setattr(monitor_page, "background", lambda function, *a, done, **kw: done(function(), None))
    monkeypatch.setattr(monitor_page.QInputDialog, "getDouble", lambda *a, **kw: (30.0, True))
    ran = []

    class Sai:
        def host_run(self, host, *args, timeout=120, **kw):
            ran.append((host, args))
            return 0, "", ""
    page = MonitorPage.__new__(MonitorPage)
    monitor_page.QWidget.__init__(page)
    page.sai, page.host, page.raise_button = Sai(), lambda: "lab", None
    page.data = {"runs": [{"run": "r1", "name": "web", "project": "/srv/app"}]}
    page.chosen_run = lambda: ("r1", "web")
    page.acted = lambda *a: None
    page.load_spend = lambda: ran.append("read")
    page.set_limit()
    assert ran == [("lab", ("spend", "limit", "set", "--project=/srv/app", "--month", "30.00")), "read"]
    page.data = {"runs": [{"run": "r1", "name": "web"}]}
    page.set_limit()
    assert ran[-2] == ("lab", ("spend", "limit", "set", "--all", "--month", "30.00"))
    page.deleteLater()


# -- P19: saving a file that is read-only -------------------------------------------------------------------------------

def test_a_read_only_file_is_made_writable_after_one_question_and_saved(qapp, tmp_path, wait, monkeypatch):
    import stat as stat_
    from sandbox_ai_app import files
    from test_files_review_p19 import editor
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    window = editor(tmp_path, wait, "locked.txt", "one\n")
    try:
        (tmp_path / "locked.txt").chmod(0o444)
        with pytest.raises(files.ReadOnly) as refused:
            files.Root(tmp_path).write_file("locked.txt", b"x")
        assert stat_.S_IMODE(refused.value.mode) == 0o444
        window.text.setPlainText("two\n")
        assert window.save()
        assert wait(lambda: (tmp_path / "locked.txt").read_text() == "two\n" and not window.saving, 10)
        assert stat_.S_IMODE((tmp_path / "locked.txt").stat().st_mode) == 0o644, "its owner's write bit, nothing else"
        asked = [str(text) for _title, text, *_ in widgets.SHOWN if "read-only" in str(text)]
        assert asked and "Change its permissions first" not in asked[0]
    finally:
        window.close()
        window.deleteLater()


def test_a_no_to_making_it_writable_leaves_the_file_as_it_is(qapp, tmp_path, wait, monkeypatch):
    from test_files_review_p19 import editor
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    monkeypatch.setattr(widgets, "SHOWN", [])
    window = editor(tmp_path, wait, "locked.txt", "one\n")
    try:
        (tmp_path / "locked.txt").chmod(0o444)
        window.text.setPlainText("two\n")
        window.save()
        assert wait(lambda: not window.saving, 10)
        assert (tmp_path / "locked.txt").read_text() == "one\n"
        assert (tmp_path / "locked.txt").stat().st_mode & 0o222 == 0
    finally:
        window.modified = lambda: False
        window.close()
        window.deleteLater()


# -- P21: the display size of a browser on another host ----------------------------------------------------------------

def test_a_hosts_browser_changes_its_displays_size_there(qapp, tmp_path, monkeypatch):
    from sandbox_ai_app import vnc_view as V
    from test_browser_frame import connected
    ran = []

    class Sai:
        def host_run(self, host, *args, timeout=120, **kw):
            ran.append((host, args))
            return 0, "{}", ""

    class Forward:
        sai, host, local, users = Sai(), "lab", tmp_path / "vnc.sock", 1

        def __getattr__(self, name):  # (check, remake, retarget, release: nothing to do in this test)
            return lambda *a, **kw: None
    monkeypatch.setattr(widgets, "background", lambda function, *a, done, **kw: done(function(), None))
    panel = connected(V.BrowserPanel("Browser: web", "/run/there/vnc.sock", kind="chromium", name="web",
                                     forward=Forward()))
    panel.instance_key = "lab:web"
    commands = {entry[0]: entry for entry in panel.size_commands()}
    assert all(entry[2] for entry in commands.values()), "every size offered: asked of the display on its host"
    commands["1600x1000"][5]()
    assert ran == [("lab", ("browser", "size", "web", "1600x1000", "--json"))]
    assert not (tmp_path / V.SIZE_REQUEST).exists(), "nothing written here: the display is the host's"
    panel.close()


def test_a_hosts_refusal_of_the_size_is_said(qapp, tmp_path, monkeypatch):
    from sandbox_ai_app import vnc_view as V
    from test_browser_frame import connected

    class Sai:
        def host_run(self, host, *args, timeout=120, **kw):
            return 1, "", "sandbox-ai browser: its display keeps its size: no RandR"

    class Forward:
        sai, host, local, users = Sai(), "lab", tmp_path / "vnc.sock", 1

        def __getattr__(self, name):  # (check, remake, retarget, release: nothing to do in this test)
            return lambda *a, **kw: None
    monkeypatch.setattr(widgets, "background", lambda function, *a, done, **kw: done(function(), None))
    said = []
    panel = connected(V.BrowserPanel("Browser: web", "/run/there/vnc.sock", kind="chromium", name="web",
                                     forward=Forward()))
    monkeypatch.setattr(panel, "say", lambda text, *a: said.append(text))
    panel.choose_size((1600, 1000))
    assert any("no RandR" in text for text in said), said
    panel.close()


def test_a_hosts_size_answer_of_a_size_asked_before_is_not_said_and_a_refusal_says_its_words(qapp, tmp_path,
                                                                                            monkeypatch):
    """Live on the Mac 2027-01-01 (Fit the display to the view, a browser on another host): the view grew smaller while
    `browser size 1118x728` ran there; the next size was asked, the display took it, and the first one's answer came
    8 s later - "did not take 1118x728" - and was said, as the raw JSON of the host's answer ("could not be asked for:
    {\\n  "ok": false, ..."). An answer to a size asked before the last one is left alone; a refusal says its words."""
    import json
    from sandbox_ai_app import vnc_view as V
    from test_browser_frame import connected
    pending = []

    class Sai:
        def host_run(self, host, *args, timeout=120, **kw):
            raise AssertionError("run through the deferred background only")

    class Forward:
        sai, host, local, users = Sai(), "lab", tmp_path / "vnc.sock", 1

        def __getattr__(self, name):  # (check, remake, retarget, release: nothing to do in this test)
            return lambda *a, **kw: None
    monkeypatch.setattr(widgets, "background", lambda function, *a, done, **kw: pending.append(done))
    said = []
    panel = connected(V.BrowserPanel("Browser: web", "/run/there/vnc.sock", kind="chromium", name="web",
                                     forward=Forward()))
    monkeypatch.setattr(panel, "say", lambda text, *a: said.append(text))

    def refusal(size):
        return 1, json.dumps({"ok": False, "error": f"web: its browser's display did not take {size}", "status": 1},
                             indent=2), ""
    before = len(pending)  # (the panel's own background reads, if any, are not these)
    panel.size_there((1118, 728))
    first = pending[before]
    panel.size_there((818, 488))
    second = pending[before + 1]
    first(refusal("1118x728"), None)  # (the first one's late answer: the display has the second size by now)
    assert said == [], said
    assert panel.size_asked == (818, 488), "the last size asked is still waited for"
    second(refusal("818x488"), None)
    assert len(said) == 1 and "did not take 818x488" in said[0] and "{" not in said[0] and '"ok"' not in said[0], said
    panel.close()
