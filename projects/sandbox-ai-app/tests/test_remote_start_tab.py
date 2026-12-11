"""User report 2026-12-03: a new start's terminal tab on another host had every entry of its menu greyed out but
Close and Rename - the app finds a start's session by its tab's tag (run.json app_tab), and ssh carried no tag to the
start there. The start's command line for the host now exports it (hosts.remote_command), the tab keeps it."""
import importlib.util
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def hosts_module(tmp_path):
    spec = importlib.util.spec_from_file_location("hosts_for_tab_tag", ROOT / "sandbox" / "hosts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Sai:
    def __init__(self, hosts):
        self.hosts = hosts

    def host_terminal(self, name, *args, env=None):
        entry = {"ssh": "me@lab.example"}
        return ["ssh", "-tt", "me@lab.example", self.hosts.remote_command(entry, list(args), env=env)]


class OldSai(Sai):
    def host_terminal(self, name, *args):  # (a sandbox-ai before 0.2.63: no env)
        return super().host_terminal(name, *args)


def test_a_start_on_a_host_carries_its_tabs_tag(tmp_path):
    from sandbox_ai_app import terminal
    hosts = hosts_module(tmp_path)
    sai = Sai(hosts)
    argv = sai.host_terminal("lab", "claude", "--workspace", "/srv/app")
    tagged = terminal.tag_remote_start(sai, "lab", argv, "0123abcd")
    assert tagged[:-1] == argv[:-1]
    assert hosts.neutral_script(tagged[-1]).startswith("export SANDBOX_AI_APP_TAB=0123abcd; ")
    assert terminal.remote_words(tagged[-1]) == terminal.remote_words(argv[-1])  # the same start
    # an attach, a command that is no start, a machine's own start, an older sandbox-ai: as they are
    attach = sai.host_terminal("lab", "attach", "box")
    assert terminal.tag_remote_start(sai, "lab", attach, "0123abcd") == attach
    assert terminal.tag_remote_start(sai, "lab", ["sandbox-ai", "claude"], "0123abcd") == ["sandbox-ai", "claude"]
    assert terminal.tag_remote_start(OldSai(hosts), "lab", argv, "0123abcd") == argv


def test_a_new_start_tab_on_a_host_is_made_with_its_tag_through_the_page(tmp_path, monkeypatch, qapp):
    """Review of 0.2.63 (commit 8453db8a4, user report 2026-12-03): the function above alone does not keep the grey
    menu away - the Terminals page has to call it when it makes a start's tab on another host. The tab's ssh command
    carries the export of the tab's tag (the session is found by it)."""
    import shutil
    import pytest
    pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
    from conftest import open_tab
    from sandbox_ai_app import backend, terminal as terminal_module, widgets
    if terminal_module.MISSING:
        pytest.skip(f"QtWebEngine is not installed: {terminal_module.MISSING}")
    monkeypatch.setattr(terminal_module, "available", lambda web=None: (True, ""))
    monkeypatch.setattr(widgets, "SHOWN", [])
    ssh = tmp_path / "sshbin" / "ssh"
    ssh.parent.mkdir()
    ssh.write_text("#!/bin/sh\nexec sleep 60\n")
    ssh.chmod(0o755)
    hosts = hosts_module(tmp_path)
    here = Path(__file__).resolve().parent
    web = tmp_path / "web"
    (web / "vendor").mkdir(parents=True)
    for name in ("terminal.html", "terminal.js"):
        shutil.copy(here.parent / "sandbox_ai_app" / "web" / name, web / name)
    for name in ("xterm.js", "addon-fit.js", "xterm.css"):
        shutil.copy(here / "fake_xterm" / name, web / "vendor" / name)
    stand_in = backend.SandboxAI()
    monkeypatch.setattr(stand_in, "host_terminal", lambda name, *args, env=None: [
        str(ssh), "-tt", "me@lab.example", hosts.remote_command({"ssh": "me@lab.example"}, list(args), env=env)])
    page = terminal_module.TerminalsPage(web, sai=stand_in)
    monkeypatch.setattr(page, "host_of", lambda argv: "lab")
    try:
        view = open_tab(page, stand_in.host_terminal("lab", "claude", "--workspace", "/srv/app"), "lab: claude")
        script = hosts.neutral_script(view.argv[-1])
        assert script.startswith("export SANDBOX_AI_APP_TAB="), view.argv
        tag = script.split("SANDBOX_AI_APP_TAB=", 1)[1].split(";", 1)[0]
        assert len(tag) == 16 and int(tag, 16) >= 0, "a tag of the page's own making"
    finally:
        page.close_all()
        page.deleteLater()
