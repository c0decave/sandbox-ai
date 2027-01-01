"""Split out of test_ui.py: test_ui_window."""
import json  # noqa: F401
import pytest  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import time  # noqa: F401
from PySide6.QtCore import Qt  # noqa: F401
from conftest import read_now  # noqa: F401
from pathlib import Path  # noqa: F401
from sandbox_ai_app import backend  # noqa: F401
from sandbox_ai_app import i18n  # noqa: F401
from sandbox_ai_app import theme  # noqa: F401
from sandbox_ai_app import widgets  # noqa: F401
from test_ui import (  # noqa: F401
    HERE, QtWidgets, ask, env, fake_run, pytestmark, remote_question, window,
)


def test_a_risk_found_at_start_stays_on_screen(qapp, env, monkeypatch):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "x"))
    sai = backend.SandboxAI()
    risk = backend.InsideSandbox(str(sai.directory), str(Path(sai.directory).parent))
    w = MainWindow(sai, check_updates=False, approvals_interval=0, risk=risk)
    try:
        assert not w.banner.isHidden() and str(sai.directory) in w.banner.text() and "agent may have changed" in w.banner.text()
        assert w.banner.textFormat() == QtWidgets.QLabel().textFormat().PlainText
    finally:
        w.shutdown()
        w.deleteLater()


# -- notifications, project configurations --


def test_notification_bodies_are_escaped(window):
    from PySide6.QtWidgets import QSystemTrayIcon
    shown = []
    window.tray = type("Tray", (), {"showMessage": lambda self, *a: shown.append(a), "hide": lambda self: None})()
    window.sai.save_setting("notifications", True)
    window.sai.save_setting("notify_style", "system")  # the desktop's notifications
    try:
        window.notify("sandbox-ai asks: <b>x</b>\x1b", "open <a href='https://evil.example'>here</a> & more")
    finally:
        window.sai.save_setting("notify_style", "themed")
    title, text, icon = shown[0][:3]
    assert title == "sandbox-ai asks: <b>x</b>\\x1b", "the title is plain text: shortened and printable, not escaped"
    assert "<a" not in text and "&lt;a href=" in text and "&amp; more" in text
    assert icon == QSystemTrayIcon.MessageIcon.Warning, "a question is a warning"
    # In the app's theme (the default): a popup showing the text as it is (rich text made of escaped parts only),
    # nothing sent to the tray.
    window.notify("t <b>bold</b>", "<img src=x>", level="error")
    toast = window.notifier.toasts[-1]
    assert len(shown) == 1 and toast.level == "error" and toast.text.plain() == "<img src=x>"
    assert "<img" not in toast.text.html() and "&lt;img src=x&gt;" in toast.text.html()
    window.notifier.close_all()
    assert window.notifier.toasts == []


def test_open_project_folder_reviews_before_it_trusts(window, env, monkeypatch):
    project = env / "proj"
    project.mkdir()
    (project / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "opencode",
                                                          "options": ["--allow-pypi"]}))
    launch = window.launch  # the Expert view of the Start page: a folder opened is the Board's to open
    # Opened: the file is shown as the start of both views - and trusted by nobody; Start waits for Apply.
    assert launch.load_project(str(project))
    assert window.sai.launcher.trusted_configs() == {}
    assert window.board.directory == str(project) and window.project == str(project)
    assert launch.agent.currentText() == "opencode" and launch.workspace() == str(project)
    assert "--allow-pypi" in launch.argv(), "the start names every option itself (a start passes --no-config)"
    assert widgets.SHOWN[-1][0] == "Board" and "not trusted yet" in widgets.SHOWN[-1][1]
    # Start asks what Apply asks (user 2026-12-13: asked, never only refused "Not started"): the file as it is shown,
    # Write and trust - the human says no: nothing is trusted, nothing starts.
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    assert launch.start() is False and not window.started
    title, text, details = widgets.SHOWN[-1]
    assert title == "Write and trust" and "not trusted yet" in text and "--allow-pypi" in text + str(details)
    assert window.sai.launcher.trusted_configs() == {} and not window.started
    # Review and trust… (the project's own folder again) is the Board's Apply: the file shown, then - only after a
    # yes - written and trusted exactly as shown.
    launch.load_project(str(project))
    assert window.sai.launcher.trusted_configs() == {}
    title, text, details = widgets.SHOWN[-1]
    assert "--allow-pypi" in text + str(details) and "opencode" in text + str(details)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    launch.review_button.click()
    from conftest import wait_until
    assert wait_until(QtWidgets.QApplication.instance(), lambda: window.sai.review_project(project).trusted, 30)
    # A file the launcher would refuse is shown, never trusted.
    evil = env / "evil"
    evil.mkdir()
    (evil / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "claude",
                                                       "options": ["--config", "/tmp/elsewhere.json"]}))
    count = len(window.started)
    launch.load_project(str(evil))
    assert not window.sai.review_project(evil).trusted
    assert window.board.untrusted.get(window.board.key_of(str(evil))), "shown on the board as not trusted"
    assert "--config" in launch.preview.toPlainText() and "not trusted yet" in widgets.SHOWN[-1][1]
    # (Start asks what Apply asks - the board as it is shown, which has not got the refused option. The human says no:
    # nothing is written, nothing trusted, nothing starts. Before, the yes of the lines above was still set here and
    # the file was written in the background: this line passed only while that had not finished - red on a fast run)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    assert launch.start() is False and len(window.started) == count
    assert widgets.SHOWN[-1][0] == "Write and trust" and "--config" not in widgets.SHOWN[-1][1]
    assert not window.sai.review_project(evil).trusted
    assert "--config" in (evil / ".sandbox-ai.json").read_text(), "the file is as it was"
    # After a yes: exactly what was shown is written and trusted - never the option the launcher refuses.
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    assert launch.start() is False and len(window.started) == count
    assert wait_until(QtWidgets.QApplication.instance(), lambda: window.sai.review_project(evil).trusted, 30)
    assert "--config" not in (evil / ".sandbox-ai.json").read_text()


# -- updates, themes, languages --


def test_update_notice(window, wait):
    window.update_checked(0, "installed: 0.9.0 (/x)\navailable: 0.10.1 (https://example.org)\nsignature: good, by "
                             "the trusted key SHA256:x\n", "")
    assert "0.10.1 is available" in window.system.update_text.text() and "0.10.1" in window.update_label.text()
    assert not window.update_notice.isHidden()  # in the status line (Update now… where the copy can: test_self_update)
    window.update_checked(0, "installed: 0.10.1 (/x)\navailable: 0.10.1 (https://example.org)\n", "")
    assert "up to date" in window.system.update_text.text() and window.update_notice.isHidden()
    window.update_checked(1, "", "sandbox-ai update: this copy was not installed by install.sh")
    assert window.system.update_text.text() == "No update information: this copy was not installed by install.sh"
    # The real command, asynchronously: the window is not blocked while it runs.
    began = time.monotonic()
    window.check_updates()
    assert time.monotonic() - began < 0.5
    assert wait(lambda: not window.update_check.running, 90)
    assert window.system.update_text.text() != "Checking for a newer sandbox-ai…"


def test_themes_are_applied_and_saved(window, qapp):
    system = window.system
    system.theme.setCurrentIndex(system.theme.findData("dark"))
    qapp.processEvents()  # applied after the combo box's own event (theme.apply_soon)
    assert theme.is_dark() and theme.current() == "dark" and window.sai.settings()["theme"] == "dark"
    system.theme.setCurrentIndex(system.theme.findData("light"))
    qapp.processEvents()
    assert not theme.is_dark()
    # Every theme of the app is offered, applied at once and saved; the board and the navigation follow it.
    assert [system.theme.itemData(i) for i in range(system.theme.count())] == list(theme.THEMES)
    for name in ("hacker", "cyberpunk", "amber", "unicorn", "win311", "mac", "fallout"):
        system.theme.setCurrentIndex(system.theme.findData(name))
        qapp.processEvents()
        assert theme.current() == name and window.sai.settings()["theme"] == name
        assert theme.is_dark() == theme.THEMES_DATA[name]["dark"]
        qapp.processEvents()
        assert window.board.view.backgroundBrush() is not None
        image = window.nav_item("launch").icon().pixmap(20, 20).toImage()
        tints = {image.pixelColor(x, y).name() for x in range(20) for y in range(20) if image.pixelColor(x, y).alpha() > 200}
        assert theme.colors()["nav_text"] in tints, "the navigation's icons take the theme's colour"
    system.theme.setCurrentIndex(system.theme.findData("system"))
    qapp.processEvents()  # (applied now: left pending, it was applied in a later test's event loop - round 2)
    assert window.sai.settings()["theme"] == "system"
    system.language.setCurrentIndex(system.language.findData("de"))
    assert window.sai.settings()["language"] == "de"


def test_the_window_in_german(qapp, env, monkeypatch):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "x"))
    i18n.set_language("de")
    w = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    try:
        assert [w.nav.item(i).text() for i in range(w.nav.count())][:5] == [
            "PROJEKT", "Board", "Sitzungen", "Terminals", "Freigaben"]
        assert [w.view_switch.buttons[key].text() for key in ("board", "launch")] == ["Board", "Experte"]
        assert w.approvals.allow_button.text() == "Einmal erlauben"
        assert w.launch.form.tabText(1) == "Netzwerk"
    finally:
        w.shutdown()
        w.close()
        w.deleteLater()


def test_main_starts_quietly_without_sandbox_ai(qapp, monkeypatch):
    """Without a sandbox-ai the start asks (first_start: install, choose the folder, Quit) - Quit ends it with 1, and
    no box only says so."""
    from sandbox_ai_app import main
    monkeypatch.setattr(backend, "locate", lambda: (_ for _ in ()).throw(backend.Unavailable("missing")))
    monkeypatch.setattr(backend, "setting", lambda name, *_a: "en" if name == "language" else "")
    shown = []
    monkeypatch.setattr(widgets, "warn", lambda *a, **kw: shown.append((a, kw)))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # (Quit)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(QtWidgets, "QApplication", type("A", (), {"__init__": lambda self, *a: None,
                                                                    "instance": staticmethod(lambda: None),
                                                                    "setApplicationName": lambda self, n: None}))
    assert main.main([]) == 1 and not shown
    assert [title for title, _text, _ in widgets.SHOWN] == ["sandbox-ai not found"]


def test_no_shell_with_untrusted_strings():
    for path in (HERE.parent / "sandbox_ai_app").glob("*.py"):
        text = path.read_text()
        assert "shell=True" not in text and "os.system(" not in text, path
    assert subprocess.run([sys.executable, "-c", "print(1)"], capture_output=True).returncode == 0


# -- devices and limits of a running sandbox --


def test_devices_and_limits_of_a_running_sandbox(window, env, monkeypatch, wait):
    from sandbox_ai_app import ui
    run = fake_run(env)
    (run / "devices.json").write_text(json.dumps(["/dev/video0"]))
    page = window.sandboxes
    read_now(page)
    page.table.selectRow(0)
    if not (window.sai.directory / "devices.py").is_file():
        pytest.skip("this sandbox-ai has no devices command")
    assert wait(lambda: "/dev/video0" in page.devices_label.text(), 20), page.devices_label.text()
    calls = []
    monkeypatch.setattr(window.sai, "device_candidates", lambda: [("/dev/video1", None, "a camera"),
                                                                 ("/dev/mem", "raw memory", None)])
    monkeypatch.setattr(window.sai, "device_check", lambda path: (path, ["a camera: the agent can take pictures"]))
    monkeypatch.setattr(window.sai, "add_device", lambda run, path: calls.append(("add", run, path)) or (0, "added", ""))
    monkeypatch.setattr(window.sai, "remove_device", lambda run, path: calls.append(("remove", run, path)) or (0, "", ""))
    monkeypatch.setattr(window.sai, "set_limits", lambda run, *values: calls.append(("limits", run, values)) or (0, "", ""))
    shown = []

    class FakeDevices:
        def __init__(self, parent, candidates, title=None, **kwargs):
            shown.append(candidates)

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def path(self):
            return "/dev/video1"

    class FakeLimits:
        def __init__(self, parent, run, host="local", current=None, note=None):
            shown.append(("limits", host, current))

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def values(self):
            return "4g", "", "none"
    monkeypatch.setattr(ui, "DeviceDialog", FakeDevices)
    monkeypatch.setattr(ui, "LimitsDialog", FakeLimits)
    monkeypatch.setattr(window.sai, "limits_shown", lambda run, host="local": {"memory": 8 << 30, "memory_high": None,
                                                                               "cpus": None, "pids": 512})
    page.add_device()
    assert wait(lambda: calls, 20) and calls[0] == ("add", "claude-abc", "/dev/video1")
    assert shown[0][1][1] == "raw memory", "refused devices are listed with the launcher's reason"
    assert any("take pictures" in text for _, text, _ in widgets.SHOWN), "the launcher's notes before adding"
    assert wait(lambda: not widgets.busy(page), 20)  # the add has finished (its button is greyed out until then)
    page.remove_device()
    assert wait(lambda: len(calls) == 2, 20) and calls[1] == ("remove", "claude-abc", "/dev/video0")
    page.limits()
    assert wait(lambda: len(calls) == 3, 20) and calls[2] == ("limits", "claude-abc", ("4g", "", "none"))
    assert shown[-1] == ("limits", "local", {"memory": 8 << 30, "memory_high": None, "cpus": None, "pids": 512}), \
        "the dialog is filled with the limits it has now"


def test_workspaces_of_a_running_sandbox(window, env, monkeypatch, wait):
    from sandbox_ai_app import ui
    fake_run(env)
    page = window.sandboxes
    entries = [{"host": "/home/me/project", "sandbox": "/work", "mode": "rw", "source": "start"},
               {"host": "/home/me/docs", "sandbox": "/workspaces/docs", "mode": "ro", "source": "added"}]
    monkeypatch.setattr(window.sai, "workspaces", lambda run: entries)
    read_now(page)
    page.table.selectRow(0)
    assert wait(lambda: "/workspaces/docs" in page.workspaces_label.text(), 20), page.workspaces_label.text()
    assert "/work " not in page.workspaces_label.text(), "only the added ones"
    calls = []
    monkeypatch.setattr(window.sai, "add_workspace", lambda run, d, ro: calls.append(("add", run, d, ro)) or (0, "", ""))
    refusal = "sandbox-ai workspace: /workspaces/docs is in use by a process (1234 claude); --force detaches it"
    answers = iter([(1, "", refusal), (0, "removed", "")])
    monkeypatch.setattr(window.sai, "remove_workspace",
                        lambda run, value, force: calls.append(("remove", run, value, force)) or next(answers))

    class FakeWorkspace:
        def __init__(self, parent, run, host="local", **kwargs):
            self.read_only = QtWidgets.QCheckBox()

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def directory(self):
            return "/home/me/more"

        def name(self):
            return ""
    monkeypatch.setattr(ui, "WorkspaceDialog", FakeWorkspace)
    shown = len(widgets.SHOWN)
    page.add_workspace()
    assert wait(lambda: calls, 20) and calls[0] == ("add", "claude-abc", "/home/me/more", False)
    assert any("can write" in text for _, text, _ in widgets.SHOWN[shown:]), "a writable add is confirmed first"
    assert wait(lambda: not widgets.busy(page), 20)
    page.remove_workspace()
    assert wait(lambda: len(calls) == 3, 20), calls
    assert calls[1] == ("remove", "claude-abc", "/workspaces/docs", False)
    assert calls[2] == ("remove", "claude-abc", "/workspaces/docs", True), "busy: asked, then forced"
    assert any(refusal in text for _, text, _ in widgets.SHOWN), "the question quotes sandbox-ai's own refusal"


def test_the_board_applies_devices_and_limits_live(window, env, monkeypatch, wait):
    fake_run(env)
    board = window.board
    board.add_node("workspace", path=str(env / "project"))
    board.add_node("devices", **{"--device": ["/dev/video0"]})
    calls = []
    monkeypatch.setattr(window.sai, "run_for", lambda workspace: "claude-abc")
    monkeypatch.setattr(window.sai, "add_device", lambda run, path: calls.append((run, path)) or (0, "ok", ""))
    board.inspect_timer.stop()  # (no other part inspected meanwhile: the live rows come for this look)
    board.inspect(board.board.first("devices"))
    assert wait(lambda: any("Live, until the sandbox ends" in w.text()
                            for w in board.inspector_holder.findChildren(QtWidgets.QLabel))), "looked up in a thread"
    button = next(b for b in board.inspector_holder.findChildren(QtWidgets.QPushButton) if "now" in b.text())
    button.click()
    assert wait(lambda: calls == [("claude-abc", "/dev/video0")], 20)


def test_the_network_dialog_shows_what_the_run_was_given_already(qapp):
    """Live (2026-11-16): ticked presets and hosts allowed with Erlauben… looked gone when the dialog was opened again -
    it always opened empty. It shows what the run may reach now (net show --json): the presets it has are ticked and
    greyed ("allowed already"), the names, addresses, networks and ports listed above; only what is new is sent."""
    from sandbox_ai_app.ui import NetworkDialog, given_network
    shown = {"run": "web", "https": [{"address": "140.82.112.3", "names": ["github.com"]},
                                     {"address": "140.82.112.5", "names": ["api.github.com"]}],
             "tcp": [{"address": "198.51.100.10", "port": 5432, "names": []}], "all_ports": ["192.0.2.0/24"],
             "host_wildcards": ["*.githubusercontent.com"], "host_ports": [3000], "dns": ["192.0.2.53"], "git": []}
    current = given_network(json.dumps(shown))
    assert current["hosts"] == {"github.com", "api.github.com", "*.githubusercontent.com"}
    presets = {"github": ["github.com", "api.github.com", "*.githubusercontent.com"], "pypi": ["pypi.org"]}
    dialog = NetworkDialog(None, presets, "Allow", {"--allow-host-port", "--dns"}, current=current)
    assert dialog.presets["github"].isChecked() and not dialog.presets["github"].isEnabled()
    assert "allowed already" in dialog.presets["github"].toolTip()
    assert not dialog.presets["pypi"].isChecked() and dialog.presets["pypi"].isEnabled()
    text = dialog.given.text()
    for part in ("github.com", "*.githubusercontent.com", "198.51.100.10:5432", "192.0.2.0/24", "3000"):
        assert part in text, text
    assert dialog.arguments() == [], "nothing new: nothing sent"
    dialog.presets["pypi"].setChecked(True)
    assert dialog.arguments() == ["--allow-pypi"]
    assert given_network("not json") is None and given_network("") is None
    plain = NetworkDialog(None, presets, "Allow", set())
    assert plain.given.isHidden() and plain.presets["github"].isEnabled()


def test_the_revoke_dialog_shows_what_the_run_has_and_a_typed_allow_is_kept_until_sent(window, monkeypatch, wait):
    """The bug class of Erlauben… (2026-11-16): Revoke… opened empty too (nothing said what the run has to take back),
    and what was typed into Allow… was gone after Cancel, a "no" or a refusal. Revoke reads net show --json as Allow
    does: the line lists it, presets the run does not have are greyed. What was typed and not sent comes back for the
    same run (drafts.py), with Empty the form; once sandbox-ai took it, it is gone."""
    from sandbox_ai_app import drafts, ui
    from sandbox_ai_app.ui import NetworkDialog, given_network
    shown = {"https": [{"address": "151.101.0.223", "names": ["pypi.org", "files.pythonhosted.org"]}], "tcp": [],
             "all_ports": [], "host_wildcards": [], "host_ports": []}
    current = given_network(json.dumps(shown))
    presets = {"pypi": ["pypi.org", "files.pythonhosted.org"], "github": ["github.com"]}
    revoke = NetworkDialog(None, presets, "Revoke", set(), current=current, op="revoke")
    assert "pypi.org" in revoke.given.text() and not revoke.given.isHidden()
    assert revoke.presets["pypi"].isEnabled() and not revoke.presets["pypi"].isChecked()
    assert not revoke.presets["github"].isEnabled() and "not allowed" in revoke.presets["github"].toolTip()
    revoke.deleteLater()
    key = ("net", "allow", "local", "claude-abc")
    first = NetworkDialog(None, presets, "Allow", {"--dns"}, draft=key)
    assert first.draft.notice.isHidden()
    first.hosts.setText("api.example.org")
    first.nets.setText("192.0.2.0/24")
    first.presets["github"].setChecked(True)
    first.reject()
    assert key in drafts.DRAFTS
    again = NetworkDialog(None, presets, "Allow", {"--dns"}, draft=key)
    assert again.hosts.text() == "api.example.org" and again.nets.text() == "192.0.2.0/24"
    assert again.presets["github"].isChecked() and not again.draft.notice.isHidden()
    other = NetworkDialog(None, presets, "Allow", set(), draft=("net", "allow", "local", "claude-xyz"))
    assert other.hosts.text() == "", "another run's dialog starts empty"
    again.draft.empty()
    assert again.hosts.text() == "" and not again.presets["github"].isChecked() and key not in drafts.DRAFTS
    for dialog in (first, again, other):
        dialog.deleteLater()
    # Through the page: refused, the draft stays; taken, it is gone.
    page = window.sandboxes
    instance = backend.Instance("run", "run:claude-abc", "claude-abc", run="claude-abc", state="running", record={})
    monkeypatch.setattr(page, "current", lambda: instance)
    monkeypatch.setattr(window.sai, "net_options", lambda op: {"--allow-host"})
    statuses, sent = [1, 0], []

    def host_run(host, *args, timeout=120):
        if args[:2] == ("net", "show"):
            return 0, json.dumps(shown), ""
        sent.append(args)
        return statuses.pop(0), "", "refused" if not sent[1:] else ""
    monkeypatch.setattr(window.sai, "host_run", host_run)

    def typed(dialog):
        if not dialog.hosts.text():
            dialog.hosts.setText("api.example.org")
        dialog.done(QtWidgets.QDialog.DialogCode.Accepted)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui.NetworkDialog, "exec", typed)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.network("allow")
    assert wait(lambda: len(sent) == 1 and not widgets.busy(page), 15)
    assert drafts.DRAFTS.get(key, {}).get("hosts") == "api.example.org", "refused: what was typed stays"
    page.network("allow")
    assert wait(lambda: len(sent) == 2 and not widgets.busy(page), 15)
    assert sent[1][:4] == ("net", "allow", "claude-abc", "--allow-host") and key not in drafts.DRAFTS


def test_the_network_dialog_offers_what_the_installed_sandbox_ai_can(qapp):
    from sandbox_ai_app.ui import NetworkDialog
    new = NetworkDialog(None, {"pypi": ["pypi.org"]}, "Allow", {"--allow-host-port", "--dns", "--git-token-env"})
    new.hosts.setText("example.org")
    new.host_ports.setText("3000 11434")
    new.dns.setChecked(True)
    assert new.arguments() == ["--allow-host", "example.org", "--allow-host-port", "3000", "--allow-host-port",
                               "11434", "--dns"]
    # (a Git login is given from Credentials since 2026-11-24: test_net_proposals_app.py)
    # An older sandbox-ai: the fields are not offered, nothing of them is passed.
    old = NetworkDialog(None, {}, "Allow", set())
    old.host_ports.setText("3000")
    old.dns.setChecked(True)
    assert old.arguments() == []
    labels = [old.layout().itemAt(i, old.layout().ItemRole.LabelRole) for i in range(old.layout().rowCount())]
    texts = [item.widget().text() for item in labels if item is not None and item.widget() is not None]
    assert "Ports on this computer" not in texts and "DNS" not in texts
    for dialog in (new, old):
        dialog.deleteLater()


def test_net_options_reads_the_installed_parser(env):
    sai = backend.SandboxAI()
    options = sai.net_options("allow")
    assert "--allow-host" in options and "--allow-tcp" in options
    assert sai.net_options("no-such-command") == set()


def test_an_edit_while_the_images_page_is_built_does_not_crash(qapp, env, monkeypatch):
    """Regression (app.log of 0.1.46): edited() started check_timer before __init__ had made it, when the editor
    changed while it was built (a theme's re-highlighting): AttributeError 'ImagesPage' has no 'check_timer'."""
    from sandbox_ai_app import images_page
    built = images_page.ImagesPage.build_editor

    def build_and_change(self):
        box = built(self)
        self.fragment.setPlainText("RUN true")  # a change before __init__ is done
        return box
    monkeypatch.setattr(images_page.ImagesPage, "build_editor", build_and_change)
    reported = []  # Qt hands an exception in a slot to sys.excepthook instead of raising it
    monkeypatch.setattr(sys, "excepthook", lambda *info: reported.append(info))
    page = images_page.ImagesPage(backend.SandboxAI(), lambda *args: None)
    assert reported == [] and page.check_timer.isSingleShot() and page.check_timer.interval() == 200


def test_the_navigation_folds_and_shrinks_to_save_room(window):
    """Sections fold one by one or all at once, the navigation becomes a strip of icons, a page reached another way
    unfolds its section, and all of it is kept for the next start."""
    from sandbox_ai_app import ui
    nav, rows = window.nav, window.nav_rows
    window.show_page("launch", raise_window=False)
    window.fold_all(True)
    assert nav.isRowHidden(rows["connections"]) and nav.isRowHidden(rows["hosts"])
    assert not nav.isRowHidden(rows["launch"])  # the current page's section stays open
    assert set(window.state.get("nav_collapsed")) == {"Monitoring", "Manage", "System"}
    window.show_page("hosts", raise_window=False)  # e.g. Ctrl+number, a tour, a link
    assert not nav.isRowHidden(rows["hosts"]) and window.current_page() == "hosts"
    window.fold_all(False)
    assert window.collapsed == set() and not nav.isRowHidden(rows["connections"])
    window.toggle_section("Manage", True)  # (the File manager is under Manage)
    window.set_compact_nav(True)
    margins = nav.contentsMargins()
    assert nav.width() == ui.COMPACT_NAV_WIDTH + margins.left() + margins.right()
    assert not window.brand.isVisibleTo(window)
    assert nav.item(rows["files"]).text() == "" and nav.item(rows["files"]).toolTip().split("\n")[0] == "File manager"
    assert not nav.isRowHidden(rows["files"])  # the strip shows every page, folded or not
    assert all(nav.isRowHidden(header) for header, _ in window.section_rows.values())
    assert window.actions["nav-compact"].isChecked() and window.state.get("nav_compact") is True
    window.set_compact_nav(False)
    assert ui.NAV_WIDTH <= nav.width() <= ui.NAV_MAX_WIDTH and nav.item(rows["files"]).text() == "File manager"
    assert nav.isRowHidden(rows["files"])  # its section is still folded
    assert nav.item(rows["launch"]).toolTip().split("\n")[0] == "Board (Ctrl+1)"  # then what the page is for


def test_a_start_in_the_apps_terminal_opens_one_tab_not_two(window, env, monkeypatch, tmp_path):
    """Regression: a start opened its terminal tab ("claude") and, once its run showed up, a second tab for the
    same sandbox (claude-PROJECT-xxxx, auto_tabs). A run started elsewhere still gets its tab."""
    read_now(window.sandboxes)  # the first read (in the background): what runs then gets no tab of its own
    from sandbox_ai_app import terminal, ui
    project = tmp_path / "not-public"
    project.mkdir()
    opened = []
    monkeypatch.setattr(terminal, "available", lambda: (True, ""))
    monkeypatch.setattr(window.terminals, "open", lambda argv, title, directory=None, done=None: (opened.append(title), done(True)))
    real_setting = backend.setting
    monkeypatch.setattr(backend, "setting", lambda name, *a, **k: True if name == "auto_tabs" else real_setting(name, *a, **k))
    assert ui.started_agent(window.sai.launch_argv("claude", ["--allow-pypi"])) == "claude"
    assert ui.started_agent(window.sai.command("build", "claude")) is None
    window.in_terminal(window.sai.launch_argv("claude", []), "claude", embedded=True, cwd=str(project))
    assert opened == ["claude"]
    before = window.tabs.count()

    def instance(run, agent="claude", folder=project):
        return backend.Instance("run", f"run:{run}", run, run=run, project=str(folder), agent=agent, state="running")
    window.sync_tabs({"run:claude-not-public-1a2b": instance("claude-not-public-1a2b")})
    assert window.tabs.count() == before  # its terminal tab shows it
    window.sync_tabs({"run:claude-not-public-1a2b": instance("claude-not-public-1a2b"),
                      "run:claude-not-public-9z9z": instance("claude-not-public-9z9z")})
    assert window.tabs.count() == before + 1  # started elsewhere (the CLI): its own tab


def test_the_mcp_catalogs_load_by_themselves_once_and_quietly(window, monkeypatch, wait):
    """The catalogs load the first time the page is shown (in the background); a problem of that automatic load
    is a line on the page, no dialog; Reload loads again and says problems as before."""
    calls = []
    monkeypatch.setattr(window.sai, "mcp_catalog", lambda: calls.append(1) or (
        [("mcp", {"name": "duckduckgo", "network": "allowlist", "title": "DuckDuckGo", "digest": None})],
        ["hub: its catalog is not signed by a trusted key"]))
    shown = len(widgets.SHOWN)
    window.show()
    window.show_page("mcp", raise_window=False)
    assert wait(lambda: window.mcp.catalog.rowCount() == 1, 10)
    assert calls == [1] and "not signed" in window.mcp.catalog_status.text()
    assert len(widgets.SHOWN) == shown  # no dialog for the automatic load
    window.show_page("launch", raise_window=False)
    window.show_page("mcp", raise_window=False)
    assert calls == [1]  # once
    window.mcp.load_button.click()
    assert wait(lambda: len(calls) == 2 and not widgets.busy(window.mcp), 10)
    assert any(title == "Catalogs" for title, *_ in widgets.SHOWN[shown:])  # asked for: said in a dialog


def test_a_theme_from_its_combo_box_is_applied_after_the_event_and_keeps_the_style(window, qapp, monkeypatch):
    """Regression (a segfault on theme change): the combo box's slot replaced the application's QStyle while the
    combo box was still handling its event. Now the theme is applied after that event, and the QStyle object is
    only replaced when the style really changes."""
    from sandbox_ai_app import theme
    theme.apply("light")
    combo = window.system.theme
    applied, styles = [], []
    monkeypatch.setattr(theme, "apply", lambda mode, app=None, real=theme.apply: applied.append(mode) or real(mode, app))
    real_set_style = QtWidgets.QApplication.setStyle
    monkeypatch.setattr(QtWidgets.QApplication, "setStyle", lambda *args: styles.append(args[-1]) or real_set_style(args[-1]))
    combo.setCurrentIndex(combo.findData("dark"))
    assert applied == []  # not inside the combo box's own signal
    qapp.processEvents()
    assert applied == ["dark"] and theme.current() == "dark"
    assert styles == []  # Fusion to Fusion: the QStyle object is not replaced
    combo.setCurrentIndex(combo.findData("system"))
    qapp.processEvents()
    assert theme.current() == "system"


def test_a_session_started_in_the_app_leaves_the_tab_of_a_run_started_elsewhere(window, env, monkeypatch, tmp_path):
    """Regression: a session started in the app's terminal counted as the app's own one-off run, so the next run of
    the same agent and project started on the command line (within two minutes) got no tab."""
    read_now(window.sandboxes)  # the first read (in the background): what runs then gets no tab of its own
    from sandbox_ai_app import terminal
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.setattr(terminal, "available", lambda: (True, ""))
    monkeypatch.setattr(window.terminals, "open", lambda argv, title, directory=None, done=None: done(True))  # a tab
    real_setting = backend.setting
    monkeypatch.setattr(backend, "setting", lambda name, *a, **k: True if name == "auto_tabs" else real_setting(name, *a, **k))
    window.in_terminal(window.sai.launch_argv("claude", [], session="work"), "claude (work)", embedded=True,
                       cwd=str(project))
    window.in_terminal(window.sai.launch_argv("claude", [], ["--session", "x"]), "claude", embedded=True,
                       cwd=str(project))  # --session among the agent's own arguments: still a one-off run
    assert len(window.own_starts) == 1
    before = window.tabs.count()

    def instance(kind, name):
        return backend.Instance(kind, f"{kind}:{name}" if kind == "session" else f"run:{name}", name,
                                run=name if kind == "run" else "claude-proj-1a2b", session=name if kind == "session"
                                else None, project=str(project), agent="claude", state="running")
    window.sync_tabs({"session:work": instance("session", "work"), "run:claude-proj-1a2b": instance("run", "claude-proj-1a2b"),
                      "run:claude-proj-cli1": instance("run", "claude-proj-cli1")})
    keys = {window.tabs.entry(i)["key"] for i in range(window.tabs.count())}
    assert window.tabs.count() == before + 2 and {"session:work", "run:claude-proj-cli1"} <= keys


def test_a_start_with_the_name_of_a_running_session_opens_its_terminal(window, env, monkeypatch, tmp_path):
    """Regression (live use): Start with the name of a session that runs already ran `sandbox-ai claude --session
    NAME` again, and the tab ended with "Session NAME is running; attach with: ..." and exit status 1. Now its
    terminal is opened (sandbox-ai session attach NAME, its open tab reused); a stopped one, another agent's or one
    of another host still starts as asked."""
    from sandbox_ai_app import terminal
    opened = []
    monkeypatch.setattr(terminal, "available", lambda: (True, ""))
    monkeypatch.setattr(window.terminals, "open", lambda argv, title, directory=None, done=None: opened.append(argv))
    page = window.sandboxes

    def session(name, state="running", agent="claude", host="local"):
        return backend.Instance("session", f"session:{name}", name, session=name, agent=agent, state=state, host=host)
    page.instances = {"session:work": session("work"), "session:old": session("old", "stopped"),
                      "session:cx": session("cx", agent="codex"),
                      "session:far": session("far", host="box")}
    window.in_terminal(window.sai.launch_argv("claude", [], session="work"), "claude (work)", embedded=True)
    assert opened[-1] == window.sai.command("session", "attach", "work")
    for name in ("old", "cx", "far", "new"):
        argv = window.sai.launch_argv("claude", [], session=name)
        window.in_terminal(argv, "claude", embedded=True)
        assert opened[-1] == argv
    argv = window.sai.launch_argv("claude", [], ["--session", "work"])  # the agent's own argument: no session
    window.in_terminal(argv, "claude", embedded=True)
    assert opened[-1] == argv


@pytest.mark.parametrize("language", ("en", "de"))
def test_rule_questions_say_what_they_ask(language):
    """Regression: a question a project's rules ask (an MCP tool call, an HTTP request, an agent's tool, a device, a
    canary) showed only its kind ("mcp"), in the table and in the notification: it was allowed blind."""
    from sandbox_ai_app import pages
    i18n.set_language(language)
    questions = {"mcp": {"server": "fetch", "tool": "fetch_page", "arguments": {"url": "https://x.example/\x1b"},
                         "rule": "ask-fetch", "ruleset": "research"},
                 "tool": {"agent": "claude", "tool": "Bash", "arguments": "rm -rf build", "rule": "r1", "ruleset": "p"},
                 "http": {"method": "POST", "url": "https://api.github.com/repos/a/b/issues", "rule": "writes",
                          "ruleset": "github"},
                 "device": {"nodes": ["/dev/ttyUSB0"], "value": "usb:1a86:7523", "rule": "d", "ruleset": "lab"},
                 "canary": {"canary": "aws-key", "summary": "the decoy key left the sandbox"}}
    seen = {"mcp": ["fetch_page", "fetch", "https://x.example/", "ask-fetch", "research"],
            "tool": ["claude", "Bash", "rm -rf build"], "http": ["POST", "https://api.github.com/repos/a/b/issues",
                                                               "writes"],
            "device": ["/dev/ttyUSB0", "lab"], "canary": ["aws-key", "the decoy key left the sandbox"]}
    for kind, question in questions.items():
        text = pages.describe({"kind": kind, **question})
        assert all(part in text for part in seen[kind]), (kind, text)
        assert "\x1b" not in text, "escaped"
        assert pages.kind_name(kind) == i18n.tr({"mcp": "MCP tool call", "tool": "agent tool", "http": "HTTP request",
                                                 "device": "device", "canary": "canary"}[kind])
    assert pages.describe({"kind": "mcp", "arguments": "x" * 1000}).count("x") < 400, "shortened"
    i18n.set_language("en")


def test_approvals_of_every_host_are_one_table_answered_on_their_host(window, env, monkeypatch, wait):
    """The other hosts' open questions are read in threads (one read per host at a time), listed with this machine's,
    keyed by (host, run, id), with a Host column and their own time left; answers go to their host over SSH; new ones
    are announced like this machine's; a host that does not answer is said."""
    from sandbox_ai_app import pages
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="dns", name="pypi.org")
    reads, ran, opened, notes = [], [], [], []
    questions = {"ct1": [remote_question(id="1700000000-1-1", kind="connect", question="connect to 192.0.2.7:443",
                                         max_scope="run"),
                         remote_question(id="1700000000-1-2", kind="browser", question="open a page",
                                         url="https://login.example/device?code=1"),
                         remote_question(id="1700000000-1-3", kind="browser", question="open a file",
                                         url="file:///etc/passwd")]}

    def host_questions(name, timeout=30, *_watch):
        reads.append(name)
        if name == "ct2":
            raise ValueError("ssh: connect to host 192.0.2.11 port 22: Connection timed out")
        return list(questions[name])
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1", "ct2"])
    monkeypatch.setattr(window.sai, "host_questions", host_questions)
    reads_at_answer = []

    def host_run(name, *args, timeout=120):
        ran.append((name, args))
        if args[:1] == ("approvals",):
            reads_at_answer.append(reads.count(name))  # the reads of that host until it took the answer
        return 0, "ok", ""
    monkeypatch.setattr(window.sai, "host_run", host_run)
    monkeypatch.setattr(pages.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    window.notify = lambda title, text, **_: notes.append((title, text))
    page = window.approvals
    page.poll()
    page.poll_remote()
    assert wait(lambda: page.open.rowCount() == 4 and "ct2" in page.remote_note.text(), 15)
    hosts = [page.open.item(r, 5).text() for r in range(4)]
    assert hosts.count("this machine") == 1 and hosts.count("ct1") == 3
    assert "from every host" in page.open_box.title() and "(3 waiting on other hosts)" in page.open_box.title()
    assert window.nav_item("approvals").text() == "Approvals  (4)"
    assert "every host" in window.nav_item("approvals").toolTip()
    assert any("on ct1" in title for title, _ in notes), "a new question of another host is announced too"
    count = len(notes)
    page.poll_remote()
    assert wait(lambda: reads.count("ct1") >= 2, 15) and len(notes) == count, "announced once"
    connect = widgets.find_row(page.open, ("ct1", "claude-r", "1700000000-1-1"))
    left = int(page.open.item(connect, 4).text().split()[0])
    assert 30 <= left <= 40, "counted down from the host's own time left"
    assert page.open.item(connect, 2).text() == "connect to 192.0.2.7:443"
    page.open.selectRow(connect)
    assert not page.allow_always_button.isEnabled(), "that host's widest answer"
    assert "ct1" in page.allow_always_button.toolTip()
    widgets.SHOWN.clear()
    page.allow_run_button.click()
    assert widgets.SHOWN == [], "answered as clicked (user 2026-11-17): no question first"
    assert wait(lambda: page.answering is None, 15)
    assert ("ct1", ("approvals", "allow", "1700000000-1-1", "--scope", "run")) in ran
    # Measured when the host took the answer, not after: the read it starts may have run before this line.
    assert wait(lambda: reads.count("ct1") > reads_at_answer[0], 15), "read again at once after an answer there"
    assert page.questions[("ct1", "claude-r", "1700000000-1-1")] and not page.allow_button.isEnabled(), \
        "answered: no second answer while that host still lists it"
    # A browser question of another host: opened here (http/https only), allowed there without opening it.
    page.open.selectRow(widgets.find_row(page.open, ("ct1", "claude-r", "1700000000-1-2")))
    assert page.allow_button.text() == "Open here and allow" and "ct1" in page.url.text()
    assert page.allow_button.isEnabled()
    page.open_here()
    assert wait(lambda: page.answering is None, 15)
    assert ("ct1", ("approvals", "allow", "1700000000-1-2", "--scope", "once", "--no-open")) in ran
    assert opened == ["https://login.example/device?code=1"]
    page.open.selectRow(widgets.find_row(page.open, ("ct1", "claude-r", "1700000000-1-3")))
    assert page.allow_button.text() == "Open here and allow" and not page.allow_button.isEnabled()
    assert "http and https" in page.allow_button.toolTip()
    count = len(ran)
    page.open_here()
    assert len(ran) == count and opened == ["https://login.example/device?code=1"], "a file: URL is never opened"
    # This machine's question is answered here, as before.
    page.open.selectRow(widgets.find_row(page.open, ("local", "claude-abc", "1700000000-1-1")))
    page.answer("deny")
    assert wait(lambda: page.answering is None, 90)
    assert (run / "approvals" / "1700000000-1-1.answer").exists()
    assert not [args for _, args in ran if args[:2] == ("approvals", "deny")]
    # A host that is gone from the list takes its questions with it.
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: [])
    page.poll_remote()
    assert wait(lambda: not page.remote and page.open.rowCount() == 0, 15)


def test_a_running_start_on_another_host_is_changed_there(window, monkeypatch, wait):
    """Allow, Revoke, Allowed, workspaces, devices and limits of a start on another host run as sandbox-ai there
    (`sandbox-ai hosts run HOST -- ...`); every dialog and question names the host; folders and devices to add are
    typed in (nothing of this computer is offered), what to take back is chosen from what that host lists; the limits
    dialog shows the limits it has now."""
    from sandbox_ai_app import ui
    page = window.sandboxes
    there = backend.Instance("run", backend.remote_key("ct1", "web"), "web", project="/srv/app", agent="claude",
                             state="running", record={}, host="ct1")
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: [there])
    ran, seen = [], []
    refusal = ("sandbox-ai workspace: /srv/data is in use by a process (321 python) in web; --force detaches it "
               "(what is open there stays usable)")
    answers = {("limits", "web", "--show", "--json"): (0, json.dumps({"memory": 8 << 30, "memory_high": 6 << 30,
                                                                      "cpus": 2, "pids": None}), ""),
               ("workspace", "remove", "web", "/workspaces/data"): (1, "", refusal),
               # What was added there, as that host lists it: removals are chosen from these.
               ("workspace", "list", "web", "--json"): (0, json.dumps([
                   {"host": "/srv/app", "sandbox": "/work", "mode": "rw", "source": "start"},
                   {"host": "/srv/data", "sandbox": "/workspaces/data", "mode": "rw", "source": "added"}]), ""),
               ("devices", "list", "web", "--json"): (0, json.dumps([
                   {"id": "1", "value": "/dev/ttyUSB0", "source": "added", "state": "attached",
                    "nodes": ["/dev/ttyUSB0"]},
                   {"id": "2", "value": "/dev/ttyUSB1", "source": "added", "state": "removed", "nodes": []},
                   {"id": "3", "value": "/dev/video0", "source": "start", "state": "attached", "nodes": []}]), "")}
    monkeypatch.setattr(window.sai, "host_run", lambda name, *args, timeout=120: ran.append((name, args)) or
                        answers.get(tuple(args), (0, "done", "")))

    class FakeNetwork:
        def __init__(self, parent, presets, title, supported=None, current=None, **kwargs):
            seen.append(("net", title, set(supported or ())))

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def arguments(self):
            return ["--allow-host", "pypi.org"]

        def kept(self):  # "keep for later starts" (net allow --keep): not chosen here
            return False

    class FakeWorkspace:
        def __init__(self, parent, run, host="local", **kwargs):
            seen.append(("workspace", run, host))
            self.read_only = QtWidgets.QCheckBox()

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def directory(self):
            return "/srv/data"

        def name(self):
            return ""

    class FakeDevices:
        def __init__(self, parent, candidates, title=None, **kwargs):
            seen.append(("device", candidates, title))

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def path(self):
            return "/dev/ttyUSB0"

    class FakeLimits:
        def __init__(self, parent, run, host="local", current=None, note=None):
            seen.append(("limits", host, current))

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def values(self):
            return "4g", "", ""
    for name, fake in (("NetworkDialog", FakeNetwork), ("WorkspaceDialog", FakeWorkspace),
                       ("DeviceDialog", FakeDevices), ("LimitsDialog", FakeLimits)):
        monkeypatch.setattr(ui, name, fake)
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("/srv/data", True))
    page.refresh_remote()
    assert wait(lambda: page.table.rowCount() == 1, 15)
    page.table.selectRow(0)

    def done(*args):
        assert wait(lambda: ("ct1", args) in ran and not widgets.busy(page), 15), (args, ran)
    page.network("allow")
    done("net", "allow", "web", "--allow-host", "pypi.org")
    assert seen[-1][1] == "Allow for web on ct1" and "--allow-host-port" not in seen[-1][2]
    page.network("revoke")
    done("net", "revoke", "web", "--allow-host", "pypi.org")
    # What it may reach…: Approvals › Inspection › Allowed now of that start, read there (its Untaint…, Keep… and
    # Copy as text there: test_approvals_page_tabs.py).
    page.show_allowed()
    approvals = window.approvals
    assert window.current_page() == "approvals" and approvals.page_tabs.currentWidget() is approvals.inspection
    assert approvals.sections.currentWidget() is approvals.allowed and approvals.header.remote_target() == ("ct1", "web")
    assert wait(lambda: ("ct1", ("net", "show", "web", "--json")) in ran, 15)
    window.show_page("sandboxes")
    widgets.SHOWN.clear()
    page.add_workspace()
    done("workspace", "add", "web", "/srv/data", "--json")  # (0.2.87: a live action with --json - live_run)
    assert seen[-1] == ("workspace", "web", "ct1") and "on ct1" in widgets.SHOWN[0][1], "a writable add is asked first"
    widgets.SHOWN.clear()
    page.remove_workspace()
    done("workspace", "remove", "web", "/workspaces/data", "--force")
    assert ("ct1", ("workspace", "list", "web", "--json")) in ran, "chosen from what that host lists"
    assert refusal in widgets.SHOWN[0][1], "the question quotes sandbox-ai's own refusal"
    page.add_device()
    done("devices", "add", "web", "/dev/ttyUSB0", "--json")
    assert seen[-1] == ("device", [], "Add device to web on ct1"), "that host's devices: typed in"
    page.remove_device()  # the one added and not removed there, by its id
    done("devices", "remove", "web", "1")
    assert ("ct1", ("devices", "list", "web", "--json")) in ran
    page.limits()
    done("limits", "web", "--memory", "4g")
    assert seen[-1] == ("limits", "ct1", {"memory": 8 << 30, "memory_high": 6 << 30, "cpus": 2, "pids": None,
                                          "swap": None, "swap_used": None, "keep": None, "kept": {}})  # (that host says no swap: 0.2.90; nothing kept: limits --keep)


def test_the_limits_and_workspace_dialogs_of_another_host(qapp):
    from sandbox_ai_app import ui
    dialog = ui.LimitsDialog(None, "web", host="ct1", current={"memory": 8 << 30, "memory_high": 6 << 30, "cpus": 1.5,
                                                               "pids": None})
    assert dialog.windowTitle() == "Limits of web on ct1"
    assert (dialog.memory.text(), dialog.cpus.text(), dialog.pids.text()) == ("8g", "1.5", "")
    assert dialog.values() == ("", "", ""), "what it has now is not set again"
    dialog.memory.setText("4g")
    dialog.pids.setText("none")
    assert dialog.values() == ("4g", "", "none")
    assert any("6g" in label.text() for label in dialog.findChildren(QtWidgets.QLabel)), "memory.high is shown"
    dialog.deleteLater()
    assert ui.size_text(512 << 20) == "512m" and ui.size_text(1000) == "1000"
    dialog = ui.WorkspaceDialog(None, "web", host="ct1")
    assert dialog.windowTitle() == "Add workspace to web on ct1"
    assert dialog.host == "ct1" and sorted(b.text() for b in dialog.browse_buttons) == ["File…", "Folder…"], \
        "ct1's folders and files are offered (listed over SSH: remote_chooser), never this computer's"
    dialog.deleteLater()
    dialog = ui.WorkspaceDialog(None, "claude-abc")
    browse = [b.text() for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() in ("Folder…", "File…")]
    assert sorted(browse) == ["File…", "Folder…"]
    dialog.deleteLater()


def test_the_add_dialogs_of_a_run_show_what_it_has_and_keep_what_was_typed(window, monkeypatch, wait):
    """The bug class of Erlauben… (2026-11-16): Add device…, Add workspace… and Add MCP server… opened as if the run
    had nothing - what was added before looked lost, and could be offered again. Each reads what the run has on its
    host as it opens: listed above, greyed in the choice. A path or name typed and not sent comes back for that run
    (drafts.py)."""
    from sandbox_ai_app import drafts, ui
    key = ("device", "local", "claude-abc")
    dialog = ui.DeviceDialog(None, [("/dev/video0", None, "a camera"), ("/dev/ttyUSB0", None, None)],
                             added=["/dev/video0"], draft=key)
    video = dialog.list.item(0)
    assert "added already" in video.text() and not video.flags() & Qt.ItemFlag.ItemIsEnabled
    assert "/dev/video0" in dialog.given.text() and not dialog.given.isHidden()
    assert dialog.list.item(1).flags() & Qt.ItemFlag.ItemIsEnabled
    dialog.edit.setText("/dev/ttyUSB0")
    dialog.reject()
    again = ui.DeviceDialog(None, [], draft=key)
    assert again.path() == "/dev/ttyUSB0" and again.given.isHidden()
    for made in (dialog, again):
        made.deleteLater()
    key = ("workspace", "ct1", "web")
    added = [{"host": "/srv/data", "sandbox": "/workspaces/data", "mode": "ro", "source": "added"}]
    dialog = ui.WorkspaceDialog(None, "web", host="ct1", added=added, draft=key)
    assert "/workspaces/data" in dialog.given.text() and not dialog.given.isHidden()
    dialog.edit.setText("/srv/more")
    dialog.name_edit.setText("more")
    dialog.read_only.setChecked(True)
    dialog.reject()
    again = ui.WorkspaceDialog(None, "web", host="ct1", draft=key)
    assert (again.directory(), again.name(), again.read_only.isChecked()) == ("/srv/more", "more", True)
    assert ui.WorkspaceDialog(None, "api", host="ct1", draft=("workspace", "ct1", "api")).directory() == "", \
        "another run's dialog starts empty"
    for made in (dialog, again):
        made.deleteLater()
    live = ui.LiveMcpDialog(None, "work", servers=[("fetch", "defined"), ("github", "")], agent="claude",
                            attached=["fetch", "helper-codex-0123abcd"])
    fetch = live.choice.findData("server:fetch")
    assert not live.choice.model().item(fetch).isEnabled() and "attached already" in live.choice.itemText(fetch)
    assert live.value() == ("server", "github"), "the first one it does not have is chosen"
    assert "fetch" in live.given.text() and "Codex as a helper" in live.given.text()
    live.deleteLater()
    drafts.DRAFTS.clear()
    # Through the page, on another host: what that host lists goes into the dialogs.
    page = window.sandboxes
    there = backend.Instance("session", backend.remote_key("ct1", "web"), "web", session="web", agent="claude",
                             state="running", host="ct1", record={"mcp_running": ["fetch"]})
    monkeypatch.setattr(page, "current", lambda: there)
    answers = {("workspace", "list", "web", "--json"): (0, json.dumps(
                   [{"host": "/srv/app", "sandbox": "/work", "mode": "rw", "source": "start"}] + added), ""),
               ("devices", "list", "web", "--json"): (0, json.dumps([
                   {"id": "1", "value": "/dev/ttyUSB0", "source": "added", "state": "attached", "nodes": []}]), "")}
    monkeypatch.setattr(window.sai, "host_run", lambda name, *args, timeout=120: answers.get(tuple(args), (0, "", "")))
    seen = []

    def opened(cls):
        def exec_(dialog):
            seen.append((cls.__name__, dialog.given.text()))
            return QtWidgets.QDialog.DialogCode.Rejected
        monkeypatch.setattr(cls, "exec", exec_)
    for cls in (ui.WorkspaceDialog, ui.DeviceDialog, ui.LiveMcpDialog):
        opened(cls)
    page.add_workspace()
    assert wait(lambda: seen and not widgets.busy(page), 15)
    assert seen[-1][0] == "WorkspaceDialog" and "/workspaces/data" in seen[-1][1] and "/work " not in seen[-1][1]
    page.add_device()
    assert wait(lambda: len(seen) == 2 and not widgets.busy(page), 15)
    assert seen[-1][0] == "DeviceDialog" and "/dev/ttyUSB0" in seen[-1][1]
    monkeypatch.setattr(window.sai, "host_mcp_servers", lambda host: [("fetch", "defined", ""), ("github", "", "")])
    page.add_mcp()
    assert wait(lambda: len(seen) == 3 and not widgets.busy(page), 15)
    assert seen[-1][0] == "LiveMcpDialog" and "fetch" in seen[-1][1]
    assert drafts.DRAFTS == {}, "nothing typed: no draft"


def test_an_action_on_another_host_reads_its_starts_again_even_while_a_read_runs(window, monkeypatch, wait):
    """Regression: refresh_remote() returned at once while a read was running, so the starts after an action showed
    what was read before it until the next minute."""
    import threading
    page = window.sandboxes
    release, reads = threading.Event(), []

    def host_instances(name, timeout=60):
        reads.append(name)
        release.wait(10)
        return [backend.Instance("session", backend.remote_key(name, "web"), "web", state="running", host=name)]
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_instances", host_instances)
    page.refresh_remote()
    assert wait(lambda: reads == ["ct1"], 10)
    page.refresh_remote(["ct1"])  # e.g. after a pause there: queued, not dropped
    assert page.remote_again
    page.refresh_remote()  # the next look: a host whose read still runs is not asked on top of it
    assert wait(lambda: not page.hosts_reading, 10) and reads == ["ct1"]
    release.set()
    assert wait(lambda: len(reads) == 2 and page.remote_reading is None, 15)
    assert not page.remote_again


def test_a_host_that_hangs_delays_no_other_and_one_removed_mid_read_is_gone(window, monkeypatch, wait):
    """Regression (review round 3, A5): the hosts were read in rounds; a host removed while its read ran was taken
    from the round without ending it, so remote_reading stayed an empty set and every later look only queued
    another one: the rows of every host froze for good. Now each host has at most one read open, a hung one delays
    no other, and a removed host's late answer is ignored."""
    import threading
    page = window.sandboxes
    # The window's own first look (a 0 ms timer) ends first: else it lands in this test's first read and is
    # (rightly) folded into one more look, which reads ct1 once more than counted below.
    QtWidgets.QApplication.processEvents()
    assert wait(lambda: page.remote_reading is None, 10)
    release, reads = threading.Event(), []

    def host_instances(name, timeout=60):
        reads.append(name)
        if name == "slow":
            release.wait(20)
        return [backend.Instance("session", backend.remote_key(name, "web"), "web", state="running", host=name)]
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["slow", "ct1"])
    monkeypatch.setattr(window.sai, "host_instances", host_instances)
    try:
        page.refresh_remote()
        assert wait(lambda: "ct1" in page.remote and "slow" in page.remote_flight, 10)
        page.refresh_remote()  # the next look: ct1 again, the hung host not on top of its read
        assert wait(lambda: reads.count("ct1") == 2 and page.remote_reading == {"slow"}, 10), (reads, page.remote_reading)
        assert reads.count("slow") == 1
        window.hosts.host_removed.emit("slow")  # removed while its read runs
        assert page.remote_reading is None and "slow" not in page.remote_names
        monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    finally:
        release.set()
    assert wait(lambda: reads.count("slow") == 1 and page.remote_reading is None, 10)
    assert "slow" not in page.remote and page.table.rowCount() == 1, "its late answer is ignored"
    page.refresh_remote()
    assert wait(lambda: reads.count("ct1") == 3 and page.remote_reading is None, 10), "the next looks still read"
    assert "slow" not in page.remote and "slow" not in page.remote_problems


def test_the_allowed_line_stays_short_after_a_port_scan(qapp):
    """Live (user 2026-12-21, "vollgemüllt"): after a pentest's port scan the Allow… dialog's line listed every one of
    ~480 IP:PORT and 18 names - a wall above the form. It is one short line: a few names and "+N more", the ports of
    an address counted, not listed; the whole list stays in What it may reach… (named in the tooltip only)."""
    from sandbox_ai_app.ui import NetworkDialog, given_network
    names = [f"name{i}.example.org" for i in range(18)]
    tcp = [{"address": "198.51.100.7", "port": p, "names": []} for p in range(1000, 1312)]
    tcp += [{"address": "203.0.113.9", "port": p, "names": []} for p in (21, 22, 25)]
    tcp += [{"address": "192.0.2.10", "port": 5432, "names": []}]
    shown = {"https": [{"address": "192.0.2.1", "names": names}], "tcp": tcp, "all_ports": [], "host_wildcards": [],
             "host_ports": []}
    dialog = NetworkDialog(None, {}, "Allow", set(), current=given_network(json.dumps(shown)))
    text = dialog.given.text()
    assert len(text) <= 320, (len(text), text)
    assert "198.51.100.7 (312 ports)" in text and "203.0.113.9 (3 ports)" in text and "192.0.2.10:5432" in text
    assert "name0.example.org" in text and "+" in text and "more" in text
    assert "1001" not in text and "lists everything" not in text
    assert "What it may reach" in dialog.given.toolTip()
