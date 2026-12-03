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
