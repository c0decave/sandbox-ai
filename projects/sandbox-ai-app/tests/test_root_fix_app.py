"""Fixes only their human can run (root's, with sudo; podman machine start) run in a terminal tab of the app on the host
they are for (root_fix, SandboxAI.host_commands_terminal) - never a command to copy (user 2026-12-25)."""
import shlex

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, root_fix  # noqa: E402


def test_this_machine_runs_the_commands_in_sh_one_after_the_other():
    sai = backend.SandboxAI()
    argv = sai.host_commands_terminal("local", [["sudo", "modprobe", "tun"], ["echo", "it's done"]])
    # (the usual tool folders first, hosts.PATH_HEAD: brew and podman are found on a Mac - audit 2026-12-25, R2)
    head = sai.module("hosts").PATH_HEAD
    assert argv == ["/bin/sh", "-c", head + "sudo modprobe tun && echo 'it'\"'\"'s done'"]
    assert shlex.split(argv[2][len(head):]) == ["sudo", "modprobe", "tun", "&&", "echo", "it's done"]


def test_another_host_runs_them_over_ssh_with_a_terminal_and_its_own_settings(monkeypatch, tmp_path):
    sai = backend.SandboxAI()
    hosts = sai.module("hosts")
    monkeypatch.setattr(hosts, "load", lambda *a, **k: {"mac": {"ssh": "me@mac.example", "port": 22}})
    monkeypatch.setattr(hosts, "known_hosts_file", lambda: tmp_path / "known_hosts")
    argv = sai.host_commands_terminal("mac", [["podman", "machine", "start", "podman-machine-default"]])
    assert argv[:2] == ["ssh", "-tt"] and "me@mac.example" in argv
    assert hosts.neutral_script(argv[-1]) == "podman machine start podman-machine-default"


@pytest.mark.parametrize("commands", [[], [["sudo", "rm\n-rf"]], [[""]], [["x"]] * 9, "sudo modprobe tun", [[1, 2]]])
def test_anything_but_a_short_list_of_plain_words_is_refused(commands):
    with pytest.raises(ValueError):
        backend.SandboxAI().host_commands_terminal("local", commands)


class Sai:
    def host_commands_terminal(self, host, commands):
        return ["on", host, *[" ".join(c) for c in commands]]


class Window(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.tabs = []

    def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
        self.tabs.append((argv, title, embedded))
        ended(0)
        return True


def test_asked_once_then_run_in_a_tab_of_the_app_where_sudo_asks(qapp, monkeypatch):
    from sandbox_ai_app import widgets
    asked = []
    monkeypatch.setattr(widgets, "confirm", lambda parent, title, text, accept, **k: asked.append((text, k)) or True)
    window, ended = Window(), []
    assert root_fix.run(window, Sai(), "ct1", [["sudo", "pacman", "-S", "tmux"]], "tmux", ended=ended.append,
                        what="tmux is not installed")
    assert window.tabs == [(["on", "ct1", "sudo pacman -S tmux"], "ct1: tmux", True)] and ended == [0]
    assert "tmux is not installed" in asked[0][0] and "sudo asks" in asked[0][0]
    assert asked[0][1]["details"] == "sudo pacman -S tmux"
    monkeypatch.setattr(widgets, "confirm", lambda *a, **k: False)
    assert not root_fix.run(window, Sai(), "ct1", [["sudo", "true"]], "x") and len(window.tabs) == 1
    assert root_fix.runnable({"commands": [["sudo", "true"]], "verdict": "manual"})
    assert not root_fix.runnable({"commands": [], "verdict": "manual"})
    assert not root_fix.runnable({"commands": [["sudo", "true"]], "verdict": "refused"})
    window.deleteLater()
