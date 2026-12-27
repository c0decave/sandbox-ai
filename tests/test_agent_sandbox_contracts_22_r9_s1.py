"""Happy/sad/edge contracts of the launcher functions dead-end round 9, slice 1 (start, launcher, fix plan) added: what
only the doctor can name offered as its fix, a DNS refusal's fix, the start without a project file it cannot take, a
free name for a start whose --name is taken, a file in the way moved aside, and the
kits' hooks asked about before the sandbox is made."""
import errno
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_agent_sandbox_contracts import ROOT, s, scenario  # noqa: F401


def test_doctor_fix(scenario):
    if scenario == "happy":  # the doctor on this terminal, a fix of the start's plan
        item = s.doctor_fix("Podman did not answer")
        assert item["commands"] == [["sandbox-ai", "doctor"]] and item["terminal"] and item["verdict"] == "offered"
        assert item["id"] == "host:doctor" and item["missing"] == "Podman did not answer"
    elif scenario == "sad":  # nothing said: still a fix, its words empty
        assert s.doctor_fix("")["commands"] == [["sandbox-ai", "doctor"]]
    else:  # needed: the start is tried again after it
        assert s.doctor_fix("x")["needed"] is True


def test_doctor_refusal(scenario):
    error = s.doctor_refusal("the lookup gave no answer; " + s.DOCTOR_HINT, "the lookup gave no answer")
    if scenario == "happy":
        assert isinstance(error, s.FIXES.Missing) and isinstance(error, ValueError)
        assert [item["id"] for item in error.fixes] == ["host:doctor"]
    elif scenario == "sad":  # the words as before: scripts and the app read them
        assert str(error).endswith("check the host with: sandbox-ai doctor")
    else:
        assert error.fixes[0]["missing"] == "the lookup gave no answer"


def test_dns_fixes(scenario):
    exc = s.Unresolved({}, {"a.example": {"error": "no_answer", "text": "timeout"}}, "in Podman's network")
    if scenario == "happy":  # no DNS in Podman's network: the doctor checks it
        (item,) = s.dns_fixes(s.parse_args(["claude"]), exc)
        assert item["commands"] == [["sandbox-ai", "doctor"]]
    elif scenario == "sad":  # through a VPN: that tunnel checked, by its own name - never "PROFILE"
        vpn = s.Unresolved({}, exc.failed, "through the VPN")
        (item,) = s.dns_fixes(SimpleNamespace(vpn="work"), vpn)
        assert item["commands"] == [["sandbox-ai", "vpn", "check", "work"]] and item["terminal"]
        assert "PROFILE" not in s.no_dns_text(vpn, "podman", None, "work") and "vpn check work" in \
            s.no_dns_text(vpn, "podman", None, "work")
    else:  # a profile name that is no name: the doctor, not a command built of it
        vpn = s.Unresolved({}, exc.failed, "through the VPN")
        (item,) = s.dns_fixes(SimpleNamespace(vpn="--x; rm"), vpn)
        assert item["commands"] == [["sandbox-ai", "doctor"]]


def test_without_project_refusal(scenario, tmp_path, monkeypatch):
    path = tmp_path / ".sandbox-ai.json"
    if scenario == "happy":  # a new start: its way on, the start without the file - a choice, never --fix's
        error = s.without_project_refusal(s.parse_args(["claude"]), path, "for codex", "the file is for codex")
        (item,) = error.fixes
        assert item["options"] == {"add": ["--no-config"], "remove": []} and item["choice"] == f"project:{path}"
        assert error.early and str(error) == "for codex"
    elif scenario == "sad":  # a kept start takes no --no-config: the words alone
        monkeypatch.setattr(s, "kept_start_key", lambda a: "web")
        error = s.without_project_refusal(s.parse_args(["claude"]), path, "for codex", "x")
        assert not getattr(error, "fixes", None) and str(error) == "for codex"
    else:  # through the real check: a file for another agent
        path.write_text('{"version": 1, "agent": "codex"}')
        with pytest.raises(s.FIXES.Missing) as refused:
            s.checked_project_document(s.parse_args(["claude"]), path, path.read_bytes())
        assert "is for codex" in str(refused.value) and refused.value.fixes[0]["id"] == "option:no-config"


def test_name_fixes(scenario):
    a = s.parse_args(["claude", "--name", "work"])
    if scenario == "happy":  # the first free name, as an option change of the start
        (item,) = s.name_fixes(a, SimpleNamespace(names_taken=lambda: {"work", "work-2"}))
        assert item["options"] == {"add": ["--name", "work-3"], "remove": ["--name"]}
        assert item["choice"] == "name:work" and item["verdict"] == "offered"
    elif scenario == "sad":  # every one taken: nothing offered
        assert s.name_fixes(a, SimpleNamespace(names_taken=lambda: {f"work-{n}" for n in range(2, 100)})) == []
    else:  # a long name: the free one still fits a start's name
        a.name = "x" * 40
        (item,) = s.name_fixes(a, SimpleNamespace(names_taken=set))
        assert s.re.fullmatch(s.SESSION_NAME, item["options"]["add"][1])


def test_moved_aside(scenario, tmp_path, capsys):
    a = s.parse_args(["claude"])
    blocker = tmp_path / "home" / ".config"
    blocker.parent.mkdir()
    blocker.write_text("a file the agent left")
    exc = OSError(errno.ENOTDIR, "Not a directory", str(blocker / "sub" / "deeper"))
    if scenario == "happy":  # asked once, moved aside, the start goes on
        attempted = []
        assert s.moved_aside(exc, a, attempted, read=lambda prompt: "y", terminal=True)
        assert not blocker.exists() and (tmp_path / "home" / ".config.old").read_text() == "a file the agent left"
        assert attempted == [f"moved:{blocker}"] and "moved" in capsys.readouterr().err
    elif scenario == "sad":  # declined, no terminal, a dry run, another error: nothing moved
        assert not s.moved_aside(exc, a, [], read=lambda prompt: "", terminal=True)
        assert not s.moved_aside(exc, a, [], read=lambda prompt: "y", terminal=False)
        a.dry_run = True
        assert not s.moved_aside(exc, a, [], read=lambda prompt: "y", terminal=True)
        assert not s.moved_aside(OSError(errno.EACCES, "denied", str(blocker)), s.parse_args(["claude"]), [],
                                 read=lambda prompt: "y", terminal=True)
        assert blocker.is_file()
    else:  # a path moved once only; a taken .old: the next free name
        (tmp_path / "home" / ".config.old").write_text("older")
        assert s.moved_aside(exc, a, [], read=lambda prompt: "y", terminal=True)
        assert (tmp_path / "home" / ".config.old-2").read_text() == "a file the agent left"
        assert not s.moved_aside(exc, a, [f"moved:{blocker}"], read=lambda prompt: "y", terminal=True)


def test_hooks_asked(scenario, monkeypatch):
    item = s.FIXES.fix("kit", "mine", "kit mine: 1 hook(s) for claude not approved: they do not run",
                       "review and approve them, in this terminal",
                       [["sandbox-ai", "kits", "trust-hooks", "mine", "--agent", "claude"]], terminal=True,
                       needed=False, ident="kit-hooks:mine")
    monkeypatch.setattr(s, "hook_fixes", lambda a: [item])
    ran = []

    def run(command, terminal):
        ran.append((command, terminal))
        return 0, []
    a = s.parse_args(["claude"])
    if scenario == "happy":  # a yes: kits trust-hooks right here, before the sandbox stages them
        assert s.hooks_asked(a, read=lambda prompt: "y", terminal=True, run_command=run) == ["kit-hooks:mine"]
        assert ran == [(item["commands"][0], True)]
    elif scenario == "sad":  # No first; without a terminal nothing is asked
        assert s.hooks_asked(a, read=lambda prompt: "", terminal=True, run_command=run) == []
        assert s.hooks_asked(a, read=Mock(side_effect=AssertionError), terminal=False, run_command=run) == []
        assert ran == []
    else:  # a dry run, an MCP server's sandbox: never asked; a failing look: nothing
        a.dry_run = True
        assert s.hooks_asked(a, read=Mock(side_effect=AssertionError), terminal=True, run_command=run) == []
        monkeypatch.setattr(s, "hook_fixes", Mock(side_effect=OSError("unreadable")))
        assert s.hooks_asked(s.parse_args(["claude"]), read=lambda prompt: "y", terminal=True, run_command=run) == []
