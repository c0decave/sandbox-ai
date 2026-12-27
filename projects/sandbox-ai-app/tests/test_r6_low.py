"""The low findings of dead-end audit round 6 (F10, F13, F14, F15): each with its fix where it is said."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, hosts_page, ssh_offer, widgets  # noqa: E402
from r6_fake import Launcher, settle, wait  # noqa: E402
from test_r6_read_again import env, top  # noqa: E402,F401

SSH = {"host-key-changed": "@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@\nHost key verification failed.",
       "key-refused": "admin@192.0.2.10: Permission denied (publickey).",
       "not-installed": "bash: line 1: sandbox-ai: command not found"}


@pytest.mark.parametrize("problem", sorted(SSH))
@pytest.mark.parametrize("renew", [False, True])
def test_the_web_certificate_of_a_host_with_an_ssh_failure_is_its_fix_then_the_certificate(top, qapp, monkeypatch,  # noqa: F811
                                                                                         problem, renew):
    """F10: Hosts > Web > Show fingerprint / Renew certificate… gave a box with OK only for a changed host key, a
    refused key or no sandbox-ai there (the fix stood on a line under it: one more click)."""
    state = {"broken": True}

    def answer(host, words):
        if host == "h1" and words[:1] == ("web",):
            if state["broken"]:
                return (127 if problem == "not-installed" else 255), "", SSH[problem]
            if words[:2] == ("web", "cert"):
                return 0, "certificate: /x/cert.pem\nSHA-256 fingerprint: AA:BB\n", ""
        return None
    launcher = Launcher(monkeypatch, top.sai, {}, answer=answer)
    monkeypatch.setattr(ssh_offer, "FIXED_AT", {})
    offered = []

    def offer(parent, sai, host, found, then=None, **kw):
        offered.append((host, found))
        state["broken"] = False
        if then is not None:
            then()
    monkeypatch.setattr(ssh_offer, "offer", offer)
    monkeypatch.setattr(widgets, "ask_first", lambda *args, **kw: True)
    monkeypatch.setattr(hosts_page, "ask_first", lambda *args, **kw: True, raising=False)
    panel = hosts_page.WebPanel(top.sai, lambda argv, title, **kw: True, top.page)
    top.page.layout().addWidget(panel) if top.page.layout() is not None else panel.show()
    panel.set_host("h1", load=True)  # (the tab is shown: its logins are asked, and the line says the same failure)
    assert wait(qapp, lambda: launcher.sent("web", host="h1") and "…" not in panel.status.text()), panel.status.text()
    settle(qapp)
    assert offered == [], "a read's failure is said on its line, never a question by itself"
    del launcher.asked[:]
    QTest.mouseClick(panel.renew_button if renew else panel.cert_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: offered), [w.windowTitle() for w in QtWidgets.QApplication.topLevelWidgets()
                                         if w.isVisible()]
    assert offered == [("h1", problem)]
    assert wait(qapp, lambda: "AA:BB" in panel.cert.text()), "after the fix the certificate is asked again"
    assert len(launcher.sent("web", "cert", host="h1")) == 2


@pytest.mark.parametrize("problem", sorted(SSH))
def test_an_ssh_failure_right_after_its_fix_is_a_box_with_the_fix_not_ok_alone(top, qapp, monkeypatch, problem):  # noqa: F811
    """F10, as it was met: the fix was done a moment ago and the command fails the same way - no second question by
    itself (never a loop), and the box that says so had OK only. It has the fix's button."""
    import time
    from PySide6.QtWidgets import QPushButton
    Launcher(monkeypatch, top.sai, {})
    monkeypatch.setattr(ssh_offer, "FIXED_AT", {("h1", problem): time.monotonic()})
    offered, again = [], []
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai, host, found, then=None, **kw: (
        offered.append((host, found)), then and then()))
    said = "sandbox-ai is not installed on h1" if problem == "not-installed" else SSH[problem]  # (the backend's words)
    widgets.warn(top.page, "Certificate", said, unlock=lambda: again.append(1), unlock_host="h1", modal=False)
    settle(qapp)
    assert offered == [], "fixed just now: not asked again by itself"
    box = next(w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible() and w is not top
               and w.windowTitle() == "Certificate")
    fix = [b for b in box.findChildren(QPushButton) if b.objectName() == "ssh_fix_button"]
    assert len(fix) == 1 and fix[0].text() == ssh_offer.fix_label("h1", problem), [
        b.text() for b in box.findChildren(QPushButton)]
    QTest.mouseClick(fix[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: offered == [("h1", problem)] and again == [1])


# -- F13: the first start --

def test_install_stays_offered_after_a_chosen_folder_that_does_not_load(tmp_path, monkeypatch):
    """After "Choose folder…" with a folder that then failed to load, the box had only "Use the installed
    sandbox-ai" and "Choose folder…": "Install sandbox-ai" came back one box later."""
    from sandbox_ai_app import first_start
    from test_first_start import answers, checkout
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("SANDBOX_AI_HOME", raising=False)
    monkeypatch.setattr(first_start, "nearby", lambda package=None: None)
    broken, installed = checkout(tmp_path / "broken"), []
    monkeypatch.setattr(first_start, "installed", lambda: False)

    def load():
        if installed and not os.environ.get("SANDBOX_AI_HOME"):
            return "sai"
        raise backend.Unavailable("sandbox-ai was not found")
    choose = answers("choose", "install")
    sai = first_start.recover(backend.Unavailable("not found"), None, choose=choose, pick=lambda: broken,
                              installer=lambda: (installed.append(1), (True, ""))[1], load=load)
    assert "install" in choose.asked[1][2], f"the second question: {choose.asked[1][2]}"
    assert sai == "sai" and installed == [1], "installed, the folder that did not load taken back, and it starts"


def test_the_start_that_gives_up_asks_whether_to_go_on(tmp_path, monkeypatch):
    """After 12 questions the app ended without a word: it asks (Try again / Quit), and goes on after a yes."""
    from sandbox_ai_app import first_start
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("SANDBOX_AI_HOME", raising=False)
    monkeypatch.setattr(first_start, "nearby", lambda package=None: None)
    told, asked = [], []

    def choose(parent, title, text, choices, cancel=None, destructive=()):
        asked.append(text)
        return "install"

    def load():
        raise backend.Unavailable("sandbox-ai was not found")
    sai = first_start.recover(backend.Unavailable("not found"), None, choose=choose, pick=lambda: "",
                              installer=lambda: (True, ""), load=load,
                              tell=lambda title, text: told.append((title, text)) or len(told) < 2)
    assert sai is None and len(asked) == 2 * first_start.ROUNDS, "once more after a yes, the end after a no"
    assert len(told) == 2 and "sandbox-ai" in told[0][1] and told[0][1].strip()


# -- F14: greyed without a reason --

def reasons(buttons):
    """{words: why} of BUTTONS that cannot do their own now: the reason on the button (its tooltip, set by
    widgets.set_enabled), "" for one greyed with nothing said."""
    return {b.text(): (b.toolTip() if getattr(b, "_tooltip", None) != b.toolTip() else "")
            for b in buttons if not b.isEnabled() or getattr(getattr(b, "_click_fix", None), "fix", None) is not None}


@pytest.mark.parametrize("what", ["hosts", "updates", "phone"])
def test_a_sandbox_ai_without_the_command_greys_nothing_without_saying_why(top, qapp, monkeypatch, what):  # noqa: F811
    """Hosts (Add…, Edit…, Remove…), Updates (Set…, Check now) and Phone channels (Save link) were greyed with their
    usual tooltip while the line beside them said the sandbox-ai is too old: each says it itself now, and a click
    offers the update."""
    from sandbox_ai_app import notify_view, update_offer, updates_view
    Launcher(monkeypatch, top.sai, {})
    kind = type(top.sai)
    for name in ("hosts_supported", "has_update_mode", "has_notify"):
        monkeypatch.setattr(kind, name, lambda self: False)
    if what == "hosts":
        page = hosts_page.HostsPage(top.sai, lambda *args, **kw: True)
        named = [page.add_button, page.edit_button, page.remove_button, page.test_button]
        page.load_hosts()
    elif what == "updates":
        page = updates_view.UpdatesPanel(top.sai, top.page)
        named = [page.set_button, page.check_button]
    else:
        page = notify_view.PhoneChannels(top.sai, top.page)
        named = [page.link_button, page.add_button]
    top.page.layout().addWidget(page)
    settle(qapp)
    said = reasons(named)
    assert len(said) == len(named) and all("update" in why.lower() for why in said.values()), said
    asked = []
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, **kw: asked.append(text) or "update")
    monkeypatch.setattr(update_offer, "run", lambda widget, sai, host, then=None, *more, **kw: asked.append(host))
    QTest.mouseClick(named[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(asked) == 2 and asked[1] == "local"), asked


@pytest.mark.parametrize("dialog", ["NewVariantDialog", "PullDialog", "BuildImageDialog"])
def test_an_images_dialogs_ok_says_what_is_missing(qapp, dialog):
    """"Create", "Pull and pin" and "Build and pin" were greyed with nothing said until their fields were filled."""
    from sandbox_ai_app import images_page
    made = {"NewVariantDialog": lambda: images_page.NewVariantDialog(None, [], None, lambda name: bool(name)),
            "PullDialog": lambda: images_page.PullDialog(None, []),
            "BuildImageDialog": lambda: images_page.BuildImageDialog(None, [])}[dialog]()
    try:
        assert not made.ok.isEnabled() and made.ok.toolTip().strip(), "greyed, and nothing says what is missing"
    finally:
        made.deleteLater()
