"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_11_agent_team_image."""
import argparse  # noqa: F401
import base64  # noqa: F401
import contextlib  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import subprocess  # noqa: F401
import threading  # noqa: F401
import types  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, rt, s, scenario, tomllib,
)
from test_agent_sandbox_contracts_07_load_ssh_key import (  # noqa: F401
    state_home,
)


# --- --with for every agent (0.1.98): the team image's layers and each companion's own configuration ----------------

def test_load_team_image_module(scenario):
    module = s.load_team_image_module()
    if scenario == "happy":
        assert module is s.load_team_image_module() and module.image(["hermes"]) == \
            "localhost/team-hermes-sandbox:latest"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no agent of the team image"):
            module.layers(["gemini"])
    else:  # the base's agents are no layers
        assert module.layers(["claude", "codex", "opencode"]) == []


def test_team_image_for(scenario):
    if scenario == "happy":
        assert s.team_image_for(["claude", "qwen", "hermes"]) == "localhost/team-hermes-qwen-sandbox:latest"
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.team_image_for(["claude", "gemini"])
    else:  # the base's agents alone: the base
        assert s.team_image_for(["codex", "opencode"]) == s.TEAM_IMAGE


def test_team_image_agents(scenario):
    if scenario == "happy":
        assert s.team_image_agents("localhost/team-dsh-sandbox:latest") == ["claude", "codex", "opencode", "dsh"]
    elif scenario == "sad":
        assert s.team_image_agents("localhost/dsh-sandbox:latest") is None
        assert s.team_image_agents("localhost/team-qwen-dsh-sandbox:latest") is None, "no build names it so"
    else:
        assert s.team_image_agents(None) is None and s.team_image_agents(s.TEAM_IMAGE) == list(s.TEAM_BASE_AGENTS)


def test_pick_team_image(scenario):
    wanted = "localhost/team-pi-sandbox:latest"
    if scenario == "happy":
        assert s.pick_team_image(wanted, ["localhost/team-pi-qwen-sandbox:latest",
                                          "localhost/team-goose-pi-qwen-sandbox:latest"]) == \
            "localhost/team-pi-qwen-sandbox:latest"
    elif scenario == "sad":  # none holds it: the wanted one (built or named by the start)
        assert s.pick_team_image(wanted, ["localhost/team-qwen-sandbox:latest", "localhost/pi-sandbox:latest"]) == \
            wanted
    else:  # there itself: taken even when a bigger one is there too
        assert s.pick_team_image(wanted, ["localhost/team-pi-qwen-sandbox:latest", wanted]) == wanted


def test_image_agents(scenario):
    if scenario == "happy":
        assert s.image_agents(s.parse_args(["qwen", "--with", "claude"])) == ["qwen", "claude", "codex", "opencode"]
    elif scenario == "sad":  # an agent's own image: its agent only
        assert s.image_agents(s.parse_args(["goose"])) == ["goose"]
    else:  # a bigger team image the start took: its other agents too
        a = s.parse_args(["claude", "--with", "hermes"])
        a.image = "localhost/team-hermes-pi-sandbox:latest"
        assert s.image_agents(a) == ["claude", "hermes", "codex", "opencode", "pi"]


def test_team_images_present(scenario, monkeypatch):
    a = s.parse_args(["claude", "--with", "hermes"])
    if scenario == "happy":
        monkeypatch.setattr(s, "logged_run", lambda *args, **kw: subprocess.CompletedProcess(
            args, 0, "localhost/team-hermes-sandbox:latest\nlocalhost/claude-sandbox:latest\n"
                     "localhost/team-sandbox:latest\n", ""))
        assert s.team_images_present(a) == ["localhost/team-hermes-sandbox:latest", "localhost/team-sandbox:latest"]
    elif scenario == "sad":  # Podman fails: none
        monkeypatch.setattr(s, "logged_run", lambda *args, **kw: subprocess.CompletedProcess(args, 125, "", "x"))
        assert s.team_images_present(a) == []
    else:  # Podman is not there at all
        def missing(*args, **kw):
            raise FileNotFoundError("podman")
        monkeypatch.setattr(s, "logged_run", missing)
        assert s.team_images_present(a) == []


def test_companion_view(scenario):
    a = s.parse_args(["claude", "--with", "goose", "--goose-enable", "updates", "--model", "opus"])
    if scenario == "happy":
        view = s.companion_view(a, "goose")
        assert view.agent == "goose" and view.goose_enable == ["updates"] and view.model is None
        assert a.agent == "claude" and a.model == "opus"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no agent --with"):
            s.companion_view(a, "pi")
    else:  # another agent of the image (its telemetry rules): with strict=False
        assert s.companion_view(a, "pi", strict=False).agent == "pi"


def test_agent_view(scenario):
    a = s.parse_args(["qwen", "--with", "hermes"])
    if scenario == "happy":
        assert s.agent_view(a, "hermes").agent == "hermes" and s.agent_view(a, "hermes") is not a
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.agent_view(a, "goose")
    else:  # the lead's own: the start itself
        assert s.agent_view(a, "qwen") is a


def test_managed_companions(scenario):
    if scenario == "happy":
        assert s.managed_companions(s.parse_args(["claude", "--with", "codex", "--with", "pi",
                                                 "--with", "hermes"])) == ["pi", "hermes"]
    elif scenario == "sad":  # a probe runs no agent
        assert s.managed_companions(s.parse_args(["claude", "--with", "pi", "--probe"])) == []
    else:  # a shell of the image (--binary): nothing started, nothing managed
        assert s.managed_companions(s.parse_args(["claude", "--with", "pi", "--binary", "bash"])) == []


def test_companion_files(scenario):
    if scenario == "happy":
        files = s.companion_files(s.parse_args(["claude", "--with", "nanobot"]))
        assert files and all(name.startswith("nanobot/") for name in files)
    elif scenario == "sad":
        assert s.companion_files(s.parse_args(["claude", "--with", "codex"])) == {}
    else:  # Qwen Code's system settings hold the run's MCP servers (its own start passes them as arguments)
        a = s.parse_args(["codex", "--with", "qwen"])
        a.mcp = ["helper-x"]
        assert "helper-x" in json.loads(s.companion_files(a)["qwen/settings.json"])["mcpServers"]


def test_companion_managed_mounts(scenario, tmp_path):
    if scenario == "happy":
        assert s.companion_managed_mounts(s.parse_args(["claude", "--with", "dsh"]), tmp_path) == [
            (tmp_path / "dsh", "/etc/dsh")]
    elif scenario == "sad":
        assert s.companion_managed_mounts(s.parse_args(["claude", "--with", "opencode"]), tmp_path) == []
    else:
        assert s.companion_managed_mounts(s.parse_args(["hermes", "--with", "claude"]), tmp_path) == [], \
            "the lead's own is hook_mount's"


def test_companion_prelude(scenario):
    if scenario == "happy":
        assert len(s.companion_prelude(s.parse_args(["codex", "--with", "hermes"]))) == 1
    elif scenario == "sad":
        assert s.companion_prelude(s.parse_args(["codex", "--with", "letta"])) == [], "no --mcp: nothing to lay in"
        a = s.parse_args(["codex", "--with", "letta"])
        a.mcp = ["x"]
        assert s.companion_prelude(a)[0].endswith("/bin/true || true"), "without rules: Letta starts all the same"
    else:
        a = s.parse_args(["codex", "--with", "letta", "--with", "hermes"])
        a.mcp = ["x"]
        assert len(s.companion_prelude(a)) == 2


def test_with_companion_prelude(scenario):
    if scenario == "happy":
        command = s.with_companion_prelude(s.parse_args(["codex", "--with", "hermes"]), ["codex", "-a"])
        assert command[:2] == ["/bin/sh", "-c"] and command[3:] == ["codex", "-a"]
    elif scenario == "sad":
        assert s.with_companion_prelude(s.parse_args(["codex"]), ["codex"]) == ["codex"]
    else:
        assert s.with_companion_prelude(s.parse_args(["codex", "--with", "claude"]), ["codex"]) == ["codex"]


def run_prelude(tmp_path, command, login=None, environ=None, terminal=True):
    """COMMAND (with_start_prelude's) run as the sandbox runs it, with a stand-in "codex" as its $0 that notes its
    arguments and, for `login`, writes LOGIN into HOME: (what it said, [arguments of each call])."""
    import pty
    calls = tmp_path / "calls.txt"
    fake = tmp_path / "codex"
    fake.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "' + str(calls) + '"\n'
                    'case " $* " in *" login "*) ' + (f'mkdir -p "$HOME/.codex"; printf "%s" \'{login}\' > '
                                                       '"$HOME/.codex/auth.json"' if login else "exit 1") + ' ;; esac\n')
    fake.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    argv = [fake if part == "codex" else part for part in command]
    env = {"HOME": str(home), "PATH": os.environ["PATH"], **(environ or {})}
    if not terminal:
        done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        said = done.stdout + done.stderr
    else:
        controller, slave = pty.openpty()
        process = subprocess.Popen(argv, env=env, stdin=slave, stdout=slave, stderr=slave, close_fds=True)
        os.close(slave)
        said = b""
        while True:
            try:
                more = os.read(controller, 65536)
            except OSError:
                break
            if not more:
                break
            said += more
        process.wait(timeout=30)
        os.close(controller)
        said = said.decode(errors="replace")
    return said, calls.read_text().splitlines() if calls.exists() else []


def test_device_login_prelude(scenario, tmp_path, monkeypatch):
    """Codex without a login in its sandbox, and nothing else configured: its device sign-in runs first."""
    monkeypatch.setattr(s.sys.stdin, "isatty", lambda: True)
    if scenario == "happy":
        a = s.parse_args(["codex"])
        lines = s.device_login_prelude(a)
        text = "\n".join(lines)
        assert '[ ! -s "$HOME/.codex/auth.json" ]' in text and '"$0"' in text and "login --device-auth" in text
        assert "analytics.enabled=false" in text, "telemetry stays off for the login too"
        assert "[ -t 0 ] && [ -t 1 ]" in text, "only on a terminal: nobody could sign in otherwise"
        assert "OPENAI_API_KEY" in text and "CODEX_API_KEY" in text
    elif scenario == "sad":
        for argv in (["claude"], ["codex", "--no-auth"], ["codex", "--auth-file", "/x/auth.json"], ["codex", "--copy-auth"],
                     ["codex", "--auth-from-session", "other"], ["codex", "--llm", "local"], ["codex", "--offline"],
                     ["codex", "--api-key", "api.openai.com=OPENAI_API_KEY"], ["codex", "--probe"],
                     ["codex", "--binary", "bash"], ["codex", "--no-provider-defaults"],
                     ["codex", "--", "-c", "model_provider=openrouter"], ["codex", "--", "exec", "do it"]):
            assert s.device_login_prelude(s.parse_args(argv)) == [], argv
    else:
        a = s.parse_args(["codex", "--with", "claude"])
        assert s.device_login_prelude(a), "the lead's login: its companions change nothing"
        helper = s.parse_args(["codex"])
        helper.helper_of = "claude"
        assert s.device_login_prelude(helper) == [], "a helper's agent runs for another agent's tasks: nobody signs in"


def test_with_start_prelude(scenario, tmp_path, monkeypatch):
    login = json.dumps({"tokens": {"access_token": "a", "refresh_token": "r", "account_id": "i"}})
    if scenario == "happy":
        command = s.with_start_prelude(s.parse_args(["codex"]), ["codex", "--sandbox", "danger-full-access"])
        assert command[:2] == ["/bin/sh", "-c"] and command[3:] == ["codex", "--sandbox", "danger-full-access"]
        said, calls = run_prelude(tmp_path, command, login=login)
        assert "Codex has no login in this sandbox: its device sign-in starts now" in said, said
        assert len(calls) == 2 and calls[0].endswith("login --device-auth"), calls
        assert calls[1] == "--sandbox danger-full-access", "then Codex itself, with its own arguments"
        assert "this login stays in this sandbox's HOME" in said and "sandbox-ai login codex" in said
        # The next start of that HOME: it has a login, nothing is asked.
        said, calls = run_prelude(tmp_path, command, login=login)
        assert "device sign-in" not in said and calls[-1] == "--sandbox danger-full-access" and len(calls) == 3
    elif scenario == "sad":
        assert s.with_start_prelude(s.parse_args(["claude"]), ["claude"]) == ["claude"]
        assert s.with_start_prelude(s.parse_args(["codex", "--no-auth"]), ["codex"]) == ["codex"]
        command = s.with_start_prelude(s.parse_args(["codex"]), ["codex"])
        said, calls = run_prelude(tmp_path, command, terminal=False)
        assert calls == [""] and "device sign-in" not in said, "no terminal: Codex itself, nobody could sign in"
        said, calls = run_prelude(tmp_path, command, environ={"OPENAI_API_KEY": "sk-x"})
        assert calls[-1] == "" and "device sign-in" not in said, "a key in the environment: nothing else is needed"
        (tmp_path / "home/.codex").mkdir(parents=True, exist_ok=True)
        (tmp_path / "home/.codex/config.toml").write_text('model = "x"\n  model_provider = "openrouter"\n')
        said, calls = run_prelude(tmp_path, command)
        assert calls[-1] == "" and "device sign-in" not in said, "a provider of its own (a kit's config.toml)"
    else:
        # The sign-in failed or was left (Ctrl-C): said, and Codex starts all the same (its own dialog asks).
        command = s.with_start_prelude(s.parse_args(["codex"]), ["codex", "-m", "o3"])
        said, calls = run_prelude(tmp_path, command, login=None)
        assert "no login was made" in said and calls[-1] == "-m o3", (said, calls)
        both = s.with_start_prelude(s.parse_args(["codex", "--with", "hermes"]), ["codex"])
        assert both[:2] == ["/bin/sh", "-c"] and "login --device-auth" in both[2] and both[2].count('exec "$0" "$@"') == 1


def test_own_environment(scenario):
    if scenario == "happy":
        assert s.own_environment(s.parse_args(["hermes"]))["HERMES_HOME"] == "/root/.hermes"
    elif scenario == "sad":
        assert s.own_environment(s.parse_args(["claude"])) == {}
    else:  # a shell of the image: its module's variables are not set (only the pinned opt-outs, elsewhere)
        assert "HERMES_HOME" not in s.own_environment(s.parse_args(["hermes", "--binary", "bash"]))


def test_unswitchable_telemetry_rules(scenario):
    if scenario == "happy":
        rules = s.unswitchable_telemetry_rules(s.parse_args(["hermes"]))
        assert rules and all(rule["id"].startswith("telemetry-hermes-") for rule in rules)
    elif scenario == "sad":
        assert all(rule["decision"] == "deny" for rule in s.unswitchable_telemetry_rules(s.parse_args(["pi"])))
    else:  # an agent of the image as a view: its own rules (Goose's model catalog's download too, unless enabled)
        view = s.companion_view(s.parse_args(["claude", "--with", "goose"]), "goose")
        assert all(rule["id"].startswith(("telemetry-goose-", "goose-"))
                   for rule in s.unswitchable_telemetry_rules(view))


def test_marked(scenario, monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    if scenario == "happy":  # a terminal: a warning yellow, what ended the start red, the text the same
        warning = s.marked("agent-sandbox: warning: /srv is shared", Terminal())
        assert "\033[33m" in warning and re.sub(r"\033\[[0-9;]*m", "", warning) == "agent-sandbox: warning: /srv is shared"
        assert "\033[31m" in s.marked("agent-sandbox: podman is gone", Terminal(), error=True)
        stream = s.SteadyStream(Terminal(), tee=True)
        print("agent-sandbox: warning: x", file=stream)
        assert "\033[33m" in stream._stream.getvalue()
    elif scenario == "sad":  # a pipe, a log file, NO_COLOR, TERM=dumb: as it is
        assert s.marked("agent-sandbox: warning: x", io.StringIO()) == "agent-sandbox: warning: x"
        monkeypatch.setenv("NO_COLOR", "1")
        assert s.marked("agent-sandbox: warning: x", Terminal()) == "agent-sandbox: warning: x"
        monkeypatch.delenv("NO_COLOR")
        monkeypatch.setenv("TERM", "dumb")
        assert s.marked("agent-sandbox: x failed", Terminal(), error=True) == "agent-sandbox: x failed"
        stream = s.SteadyStream(io.StringIO(), tee=True)
        print("agent-sandbox: warning: x", file=stream)
        assert stream._stream.getvalue() == "agent-sandbox: warning: x\n"
    else:  # not a text, empty, a tool's own line, a piece in the middle of a line: as it is
        assert s.marked(b"x", Terminal()) == b"x" and s.marked("", Terminal()) == ""
        assert s.marked("podman: error: x", Terminal()) == "podman: error: x"
        stream = s.SteadyStream(Terminal(), tee=True)
        stream.write("half ")
        stream.write("agent-sandbox: x failed\n")
        assert stream._stream.getvalue() == "half agent-sandbox: x failed\n"
# --- remote folders (sshfs://): remotefs.py mounts them on the host, the launcher gives them as folders ------------


@pytest.fixture
def remote_clean(monkeypatch):
    """REMOTE_POINTS and REMOTE_PLANNED of the launcher module, empty for one test."""
    monkeypatch.setattr(s, "REMOTE_POINTS", set())
    monkeypatch.setattr(s, "REMOTE_PLANNED", [])


def test_load_remotefs_module(scenario):
    module = s.load_remotefs_module()
    if scenario == "happy":
        assert module is s.load_remotefs_module() and module.is_remote("sshfs://h/x")
    elif scenario == "sad":
        with pytest.raises(ValueError, match="the port is 1-65535"):
            module.parse("sshfs://h:0/x")
    else:  # a local path, a URL of another kind: not remote
        assert not module.is_remote("/srv/x") and not module.is_remote("https://h/x") and not module.is_remote(None)


def test_plan_remote_mounts(scenario, tmp_path, monkeypatch, remote_clean):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    if scenario == "happy":
        a = s.parse_args(["claude", "--workspace", "sshfs://dev@build1/srv/project", "--mount",
                          "sshfs://build1/~/data:/mnt/data:ro", "--workspace-ro"])
        planned = s.plan_remote_mounts(a)
        assert [(e["source"], e["mode"], e["sandbox"]) for e in planned] == [
            ("sshfs://dev@build1/srv/project", "ro", "/work"), ("sshfs://build1/~/data", "ro", "/mnt/data")]
        assert a.workspace == planned[0]["point"] and Path(a.workspace).is_dir() and Path(a.workspace).name == "project"
        assert a.mount == [f"{planned[1]['point']}:/mnt/data:ro"]
        assert stat.S_IMODE(os.stat(Path(a.workspace).parent.parent).st_mode) == 0o700
        assert Path(planned[0]["point"]) in s.own_folders(a)  # no "sandbox-ai's own folder" warning for it
        assert s.check_given_path(Path(planned[0]["point"]), "--workspace", True) == []
    elif scenario == "sad":  # a damaged source: refused before anything is made
        a = s.parse_args(["claude", "--workspace", "sshfs://h:99999/x"])
        with pytest.raises(ValueError, match="port"):
            s.plan_remote_mounts(a)
        assert not (tmp_path / "state" / "sandbox-ai" / "remote").exists()
    else:  # nothing remote: nothing planned, nothing made; a named workspace follows its source
        a = s.parse_args(["claude", "--workspace", str(tmp_path)])
        assert s.plan_remote_mounts(a) == [] and a.workspaces == [str(tmp_path)]
        b = s.parse_args(["claude", "--workspace", f"{tmp_path},sshfs://h/srv/lib", "--workspace-name",
                          "code=sshfs://h/srv/lib"])
        [entry] = s.plan_remote_mounts(b)
        assert b.workspace_name == [f"code={entry['point']}"] and entry["sandbox"] == "/workspaces/code"


def test_restore_remote_options(scenario, tmp_path, monkeypatch, remote_clean):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = s.parse_args(["claude", "--workspace", "sshfs://h/srv/x", "--mount", "sshfs://h/y:/mnt/y:rw"])
    if scenario == "happy":  # a session's terminal: the sources again, the planned points gone
        [first, second] = s.plan_remote_mounts(a)
        assert s.restore_remote_options(a) is True
        assert a.workspaces == ["sshfs://h/srv/x"] and a.mount == ["sshfs://h/y:/mnt/y:rw"]
        assert not Path(first["point"]).exists() and not Path(second["point"]).exists()
    elif scenario == "sad":  # nothing planned: nothing to restore
        assert s.restore_remote_options(a) is False and a.workspaces == ["sshfs://h/srv/x"]
    else:  # twice: the second finds nothing
        s.plan_remote_mounts(a)
        assert s.restore_remote_options(a) is True and s.restore_remote_options(a) is False


def test_forget_planned_remote(scenario, tmp_path, monkeypatch, remote_clean):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = s.parse_args(["claude", "--workspace", "sshfs://h/srv/x"])
    if scenario == "happy":
        [entry] = s.plan_remote_mounts(a)
        s.forget_planned_remote()
        assert not Path(entry["point"]).exists() and s.REMOTE_PLANNED == []
        assert not (tmp_path / "state" / "sandbox-ai" / "remote" / a.run_id).exists()
    elif scenario == "sad":  # nothing planned: nothing happens
        s.forget_planned_remote()
        assert not (tmp_path / "state" / "sandbox-ai" / "remote").exists()
    else:  # something put into a planned point (never mounted) is never deleted: rmdir only
        [entry] = s.plan_remote_mounts(a)
        (Path(entry["point"]) / "keep.txt").write_text("x")
        s.forget_planned_remote()
        assert (Path(entry["point"]) / "keep.txt").read_text() == "x"


def test_mount_remote(scenario, tmp_path, monkeypatch, capsys, remote_clean):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    remote = s.load_remotefs_module()
    calls = []
    monkeypatch.setattr(remote, "mount", lambda entry, interactive=False: calls.append((entry["source"], interactive)))
    a = s.parse_args(["claude", "--workspace", "sshfs://dev@h/srv/x"])
    if scenario == "happy":
        [entry] = s.plan_remote_mounts(a)
        assert s.mount_remote(a) == [entry["point"]] and calls == [("sshfs://dev@h/srv/x", False)]
        assert remote.load(a.run_id)[0]["state"] == "mounted" and s.REMOTE_PLANNED[0][1] == []
        assert "changes and deletes files on dev@h" in capsys.readouterr().err
    elif scenario == "sad":  # sshfs fails: the error goes up (the start ends), nothing is said mounted
        s.plan_remote_mounts(a)
        monkeypatch.setattr(remote, "mount", lambda entry, interactive=False: (_ for _ in ()).throw(
            ValueError("could not mount sshfs://dev@h/srv/x")))
        with pytest.raises(ValueError, match="could not mount"):
            s.mount_remote(a)
        assert remote.load(a.run_id)[0]["state"] == "planned"
    else:  # nothing planned: nothing mounted
        assert s.mount_remote(s.parse_args(["claude"])) == [] and calls == []


def test_release_remote(scenario, tmp_path, monkeypatch, capsys, remote_clean):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    remote = s.load_remotefs_module()
    a = s.parse_args(["claude", "--workspace", "sshfs://h/srv/x"])
    if scenario == "happy":
        [entry] = s.plan_remote_mounts(a)
        monkeypatch.setattr(remote, "release", lambda run, **kw: [(entry["source"], entry["point"], None)])
        assert s.release_remote(a) is True and capsys.readouterr().err == ""
    elif scenario == "sad":  # a busy mount: said, with how to do it by hand
        [entry] = s.plan_remote_mounts(a)
        monkeypatch.setattr(remote, "release", lambda run, **kw: [(entry["source"], entry["point"], "busy")])
        s.release_remote(a)
        assert "could not be unmounted (busy)" in capsys.readouterr().err
    else:  # a run without remote folders: nothing to do
        a.run_id = "claude-00000000"
        assert s.release_remote(a) is False


def test_open_remote_connections(scenario, tmp_path, monkeypatch, remote_clean):
    remote = s.load_remotefs_module()
    opened = []
    monkeypatch.setattr(remote, "open_shared", lambda source: opened.append(source) or True)
    a = s.parse_args(["claude", "--workspace", "sshfs://h/srv/x", "--mount", "sshfs://h/srv/x:/mnt/x:ro"])
    if scenario == "happy":  # a terminal: each host's connection once
        monkeypatch.setattr(s.sys, "stdin", types.SimpleNamespace(isatty=lambda: True))
        assert s.open_remote_connections(a) == ["sshfs://h/srv/x"] and opened == ["sshfs://h/srv/x"]
    elif scenario == "sad":  # no terminal (the app, a script): nothing asked
        monkeypatch.setattr(s.sys, "stdin", types.SimpleNamespace(isatty=lambda: False))
        assert s.open_remote_connections(a) == [] and opened == []
    else:  # no remote folders
        monkeypatch.setattr(s.sys, "stdin", types.SimpleNamespace(isatty=lambda: True))
        assert s.open_remote_connections(s.parse_args(["claude"])) == [] and opened == []


def test_log_days_notice(scenario, tmp_path, monkeypatch, capsys):
    """Without log_days a start says (once a day: starts.log_days_notice) from when gc and its daily pass remove the
    logs older than 30 days, and how to keep them; with log_days set, for plans and when the notice fails, nothing."""
    state_home(tmp_path, monkeypatch)
    notice = Mock(return_value="logs older than 30 days ... are removed from ... sandbox-ai defaults set log_days 0")
    monkeypatch.setattr(s, "load_starts_module", lambda: SimpleNamespace(log_days_notice=notice))
    a = s.parse_args(["claude"])
    if scenario == "happy":
        assert s.log_days_notice(a, {}) == notice.return_value
        assert "agent-sandbox: note: logs older than 30 days" in capsys.readouterr().err
    elif scenario == "sad":  # the notice fails: the start goes on, nothing said
        notice.side_effect = OSError("unreadable")
        assert s.log_days_notice(a, {}) is None and capsys.readouterr().err == ""
    else:  # edge: log_days set (0 too) or a plan: nothing asked, nothing said
        assert s.log_days_notice(a, {"log_days": 0}) is None and s.log_days_notice(a, {"log_days": 7}) is None
        assert s.log_days_notice(s.parse_args(["claude", "--dry-run"]), {}) is None
        assert not notice.called and capsys.readouterr().err == ""


def test_live_run_log(scenario):
    live = {"run-1"}
    if scenario == "happy":  # the log of a run that runs, its older parts, its LLM traffic log
        for name in ("connections-20261116-100000-run-1.jsonl", "connections-20261116-100000-run-1.jsonl.3.gz",
                     "llm-traffic-20261116-100000-run-1.jsonl.2", "llm-traffic-20261116-100000-run-1.jsonl.gz"):
            assert s.live_run_log(Path("/logs") / name, live) is True
    elif scenario == "sad":  # another run, not a log of the proxy, nothing known to run
        assert s.live_run_log("connections-20261116-100000-run-2.jsonl", live) is False
        assert s.live_run_log("files.jsonl", live) is False
        assert s.live_run_log("connections-20261116-100000-run-1.jsonl", None) is False
        assert s.live_run_log("connections-20261116-100000-run-1.jsonl", set()) is False
    else:  # edge: a run id with dots, one that only begins like the live one
        assert s.live_run_log("connections-20261116-100000-a.b.jsonl.1.gz", {"a.b"}) is True
        assert s.live_run_log("connections-20261116-100000-run-10.jsonl", live) is False


def test_live_runs(scenario, monkeypatch):
    if scenario == "happy":
        monkeypatch.setattr(s, "load_starts_module", lambda: SimpleNamespace(registered_runs=lambda: {"r1": {}, "r2": {}}))
        assert s.live_runs() == {"r1", "r2"}
    elif scenario == "sad":  # they cannot be told: None (the caps go by the hour rule alone)
        def broken():
            raise OSError("no run directory")
        monkeypatch.setattr(s, "load_starts_module", lambda: SimpleNamespace(registered_runs=broken))
        assert s.live_runs() is None
    else:  # none runs
        monkeypatch.setattr(s, "load_starts_module", lambda: SimpleNamespace(registered_runs=dict))
        assert s.live_runs() == set()


def test_line_start(scenario, tmp_path):
    path = tmp_path / "log.jsonl"
    path.write_bytes(b'{"a": 1}\n' if scenario == "happy" else b'{"a": 1}\n{"cut' if scenario == "sad" else b"")
    fd = os.open(path, os.O_RDWR)
    try:
        size = os.fstat(fd).st_size
        if scenario == "happy":  # whole lines: nothing to add
            assert rt.line_start(fd, size) == b""
        elif scenario == "sad":  # a cut line: the next record starts a line of its own
            assert rt.line_start(fd, size) == b"\n"
        else:  # edge: an empty file, a size beyond the end (emptied meanwhile), a write-only descriptor
            assert rt.line_start(fd, 0) == b"" and rt.line_start(fd, 100) == b""
            only = os.open(path, os.O_WRONLY)
            try:
                path.write_bytes(b"cut")
                assert rt.line_start(only, 3) == b""
            finally:
                os.close(only)
    finally:
        os.close(fd)


def test_append_record(scenario, tmp_path):
    path = tmp_path / "files.jsonl"
    if scenario == "happy":  # made, then appended to
        rt.append_record(path, b'{"a": 1}\n')
        assert rt.append_record(path, b'{"b": 2}\n') == 18
        assert path.read_bytes() == b'{"a": 1}\n{"b": 2}\n'
    elif scenario == "sad":  # a folder that is not there: OSError for the caller (log_event says it once)
        with pytest.raises(OSError):
            rt.append_record(tmp_path / "missing/files.jsonl", b"{}\n")
    else:  # edge: after a line a killed writer cut, and with its mode
        path.write_bytes(b'{"cut')
        rt.append_record(path, b"{}\n", 0o600)
        assert path.read_bytes() == b'{"cut\n{}\n'
        rt.append_record(tmp_path / "new.jsonl", b"{}\n", 0o600)
        assert stat.S_IMODE((tmp_path / "new.jsonl").stat().st_mode) == 0o600


def test_llm_delta_digest(scenario):
    if scenario == "happy":  # the digest and length of a value as the LLM traffic log writes it
        digest, size = rt.llm_delta_digest({"role": "user", "content": "hi"})
        assert len(digest) == 16 and size == len(rt.compact_json({"role": "user", "content": "hi"}).encode())
        assert rt.llm_delta_digest({"role": "user", "content": "hi"})[0] == digest
    elif scenario == "sad":  # another value, another digest; a value that is no JSON goes as its text (default=str)
        assert rt.llm_delta_digest({"content": "a"})[0] != rt.llm_delta_digest({"content": "b"})[0]
        assert rt.llm_delta_digest({"x": object})[1] > 0
    else:  # edge: empty values, text beyond ASCII, a lone surrogate
        assert rt.llm_delta_digest("")[1] == 2 and rt.llm_delta_digest([])[1] == 2
        assert rt.llm_delta_digest("ä")[1] == 4 and rt.llm_delta_digest("\ud800")[1] > 0


def test_llm_redacted(scenario, monkeypatch):
    key = "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0"
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)  # (the setting redact_activity on; off: test_redact_activity.py)
    if scenario == "happy":  # each string redacted on its own; a secret's key takes its string
        value = {"messages": [{"content": f"use {key} --password-store=basic\""}], "metadata": {"session_id": "s1"},
                 "max_tokens": 10}
        found = rt.llm_redacted(value)
        assert found["messages"][0]["content"] == 'use [redacted] --password-store=[redacted]"'
        assert found["metadata"]["session_id"] == "[redacted]" and found["max_tokens"] == 10
        assert json.loads(rt.compact_json(found)) == found  # always JSON
    elif scenario == "sad":  # nothing to redact, values that are no strings
        assert rt.llm_redacted({"a": [1, 2.5, None, True]}) == {"a": [1, 2.5, None, True]}
        assert rt.llm_redacted(7) == 7 and rt.llm_redacted(None) is None
    else:  # edge: JSON inside a string, a key named like a secret's with no string, too deep
        assert rt.llm_redacted('{"api_key": "hunter2"}') == '{"api_key": "[redacted]"}'
        assert rt.llm_redacted({"token_count": 5, "api_key": {"v": key}}) == {"token_count": 5,
                                                                              "api_key": {"v": "[redacted]"}}
        deep = current = []
        for _ in range(rt.LLM_REDACT_DEPTH + 5):
            current.append([])
            current = current[0]
        current.append(key)
        assert key not in json.dumps(rt.llm_redacted(deep))


def test_llm_request_cut(scenario):
    if scenario == "happy":  # long strings cut, older messages left out, the request itself: cut
        for how in (["long strings"], ["answer", "older messages"], ["request"]):
            assert rt.llm_request_cut(b'{"n":1,"request":{},"truncated":' + json.dumps(how).encode() + b"}") is True
    elif scenario == "sad":  # whole, or only the answer cut: the request is whole
        assert rt.llm_request_cut(b'{"n":1,"request":{}}') is False
        assert rt.llm_request_cut(b'{"n":1,"request":{},"truncated":["answer"]}') is False
    else:  # edge: a damaged list counts as cut; "truncated" as text inside a message is not the field
        assert rt.llm_request_cut(b'{"n":1,"truncated":[x}') is True
        assert rt.llm_request_cut(b'{"n":1,"request":{"messages":["\\"truncated\\":[1]"]}}') is False

# --- the kits' plugins for Codex and OpenCode 2 (tests/test_plugins_codex_opencode2.py has the starts) ---------------

def codex_plugin_store_fixture(manifest=None, extra=None):
    """sandbox-ai's plugin store (HOME is the test's) with superpowers@sandbox-ai installed; its folder."""
    store = Path(os.environ["HOME"]) / ".local/share/sandbox-ai/plugins/claude/.claude/plugins"
    store.mkdir(parents=True, exist_ok=True)
    (store / "known_marketplaces.json").write_text(json.dumps({"sandbox-ai": {"source": {}}}))
    (store / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {"superpowers@sandbox-ai": [
        {"installPath": "/root/.claude/plugins/cache/sandbox-ai/superpowers/7.0.1"}]}}))
    root = store / "cache/sandbox-ai/superpowers/7.0.1"
    (root / ".codex-plugin").mkdir(parents=True, exist_ok=True)
    (root / ".codex-plugin/plugin.json").write_text(json.dumps(manifest or {"name": "superpowers", "hooks": {}}))
    (root / "index.js").write_text("export default { id: 'superpowers', setup() {} };\n")
    for name, text in (extra or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def test_codex_plugin_marketplace(scenario):
    if scenario == "happy":
        assert s.codex_plugin_marketplace("sandbox-ai") == "/sandbox/session/codex-marketplaces/sandbox-ai"
    elif scenario == "sad":  # always below the read-only session directory, never in the HOME
        assert not s.codex_plugin_marketplace("team").startswith("/root")
    else:
        assert s.codex_plugin_marketplace("a.b-c") .endswith("/codex-marketplaces/a.b-c")


def test_codex_plugins(scenario, tmp_path):
    home, notes = tmp_path / "home", []
    home.mkdir()
    a = s.parse_args(["codex"])
    if scenario == "happy":
        root = codex_plugin_store_fixture()
        mounts = s.codex_plugins(a, home, ["superpowers@sandbox-ai"], notes)
        assert mounts == [(root, "/root/.codex/plugins/cache/sandbox-ai/superpowers/local", "ro")]
        assert a.codex_plugins == [{"id": "superpowers@sandbox-ai", "marketplace": "sandbox-ai", "mcp": []}]
        assert (home / ".codex/plugins/cache/sandbox-ai/superpowers/local").is_dir() and a.plugin_hooks == []
    elif scenario == "sad":  # ChatGPT apps: not given; not installed: the command that installs it
        codex_plugin_store_fixture(extra={".app.json": "{}"})
        assert s.codex_plugins(a, home, ["superpowers@sandbox-ai", "x@sandbox-ai"], notes) == []
        assert any("ChatGPT apps" in n for n in notes) and any("sandbox-ai plugins codex" in n for n in notes)
        assert a.codex_plugins == []
    else:  # strict telemetry turns Codex's plugin system off: nothing given
        codex_plugin_store_fixture()
        strict = s.parse_args(["codex", "--telemetry", "strict"])
        assert s.codex_plugins(strict, home, ["superpowers@sandbox-ai"], notes) == []
        assert "plugin system off" in notes[0] and s.codex_plugins(a, home, [], []) == []


def test_opencode2_plugins(scenario, tmp_path):
    kits = s.load_kits_module()
    a, notes = s.parse_args(["opencode2"]), []
    root = codex_plugin_store_fixture()
    if scenario == "happy":
        _, installed = kits.installed("claude")
        [info] = kits.stage_store_plugins("opencode2", ["superpowers@sandbox-ai"], installed)
        kits.change_trust("opencode2", info, kits.plugin_trust_key("superpowers@sandbox-ai"))
        assert s.opencode2_plugins(a, ["superpowers@sandbox-ai"], notes) == [
            (root, "/sandbox/plugins/sandbox-ai/superpowers", "ro")]
        assert a.opencode2_plugins == ["/sandbox/plugins/sandbox-ai/superpowers"]
    elif scenario == "sad":  # not approved: not loaded, the command that approves it named
        assert s.opencode2_plugins(a, ["superpowers@sandbox-ai"], notes) == [] and a.opencode2_plugins == []
        assert "sandbox-ai plugins opencode2 trust-hooks superpowers@sandbox-ai" in notes[0]
    else:  # no module OpenCode 2 would load: never given, approved or not
        (root / "index.js").unlink()
        assert s.opencode2_plugins(a, ["superpowers@sandbox-ai"], notes) == []
        assert "no server or index module" in notes[0]


def test_codex_plugin_hooks(scenario):
    a = s.parse_args(["codex"])
    if scenario == "happy":
        a.codex_plugins, a.plugin_hooks = [{"id": "p@m"}], [{"plugin": "p@m"}]
        assert s.codex_plugin_hooks(a) and s.managed_hooks(a), "only managed hooks run then"
    elif scenario == "sad":  # Claude's plugin hooks never switch Codex's managed hooks on
        claude = s.parse_args(["claude"])
        claude.codex_plugins, claude.plugin_hooks = [{"id": "p@m"}], [{"plugin": "p@m"}]
        assert not s.codex_plugin_hooks(claude)
    else:  # plugins without hooks
        a.codex_plugins, a.plugin_hooks = [{"id": "p@m"}], []
        assert not s.codex_plugin_hooks(a) and not s.managed_hooks(a)


def test_codex_plugin_requirements(scenario):
    a = s.parse_args(["codex"])
    if scenario == "happy":
        a.codex_plugins = [{"id": "p@m", "marketplace": "m", "mcp": ["db"]}]
        found = tomllib.loads("\n".join(s.codex_plugin_requirements(a)))
        assert found["marketplaces"] == {"restrict_to_allowed_sources": True, "allowed_sources": {
            "m": {"source": "local", "path": "/sandbox/session/codex-marketplaces/m"}}}
        assert found["plugins"] == {"p@m": {"mcp_servers": {}}}
    elif scenario == "sad":  # no plugins: no requirement at all (a run without them stays as it was)
        assert s.codex_plugin_requirements(a) == []
    else:  # two plugins of one marketplace: one allowed source, both without MCP servers
        a.codex_plugins = [{"id": "p@m", "marketplace": "m"}, {"id": "q@m", "marketplace": "m"}]
        found = tomllib.loads("\n".join(s.codex_plugin_requirements(a)))
        assert list(found["marketplaces"]["allowed_sources"]) == ["m"] and set(found["plugins"]) == {"p@m", "q@m"}


def test_codex_plugin_config(scenario):
    a = s.parse_args(["codex"])
    if scenario == "happy":
        a.codex_plugins = [{"id": "p@m", "marketplace": "m"}]
        tables = s.codex_plugin_config(a)
        assert tables["plugins.\"p@m\""] == [("enabled", "true")]
        assert tables["features"] == [("remote_plugin", "false")]
        assert tables["marketplaces.\"m\""][0] == ("source_type", '"local"')
    elif scenario == "sad":  # another agent's run: nothing for Codex
        other = s.parse_args(["claude"])
        other.codex_plugins = [{"id": "p@m", "marketplace": "m"}]
        assert s.codex_plugin_config(other) == {}
    else:
        assert s.codex_plugin_config(a) == {}


def test_assigned_starts(scenario):
    if scenario == "happy":
        assert list(rt.assigned_starts("x DB_PASSWORD=1 &API2_KEY=2")) == [2, 17]
    elif scenario == "sad":
        assert list(rt.assigned_starts("no equals here")) == [] and list(rt.assigned_starts("= =")) == []
    else:  # digits belong to the run (not to names_starts'); JSON's "\n" before a name: the n is part of the run
        assert list(rt.assigned_starts("9ab=2")) == [0] and list(rt.names_starts("9ab=2")) == [1]
        text = "x\\nPASSWORD=hunter2"
        assert list(rt.assigned_starts(text)) == [2] and rt.redact_text(text) == "x\\nPASSWORD=[redacted]"


def test_redacted_json(scenario):
    if scenario == "happy":  # each string on its own: a line break is one, an escaped quote keeps its backslash
        text = rt.redacted_json({"content": "a\npassword=hunter2\nb", "note": 'x "--token=abc12345" y', "token": "t"})
        assert json.loads(text) == {"content": "a\npassword=[redacted]\nb", "note": 'x "--token=[redacted]" y',
                                    "token": "[redacted]"}
    elif scenario == "sad":  # nothing to redact; what JSON has no type for is its repr()
        assert rt.redacted_json({"a": [1, None, True]}) == '{"a": [1, null, true]}'
        assert rt.redacted_json({"when": object, 3: (1, 2)}) == '{"when": "<class \'object\'>", "3": [1, 2]}'
    else:  # edge: no escapes on request; a secret in a value JSON has no type for; nothing at all
        assert rt.redacted_json({"ä": "ö"}, ensure_ascii=False) == '{"ä": "ö"}'
        assert "hunter2" not in rt.redacted_json({"error": ValueError("password=hunter2")})
        assert rt.redacted_json(None) == "null" and rt.redacted_json("") == '""'


# --- one OAuth login callback relayed into the sandbox (runtime.oauth_callback; oauth_relay.py on the host) ----------

class _OAuthAgent(threading.Thread):
    """A login server of the agent's on the sandbox's loopback: /cb answers 302 to /done (on its own port or OTHER's),
    /done a page."""

    def __init__(self, other=None):
        super().__init__(daemon=True)
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(4)
        self.port, self.other, self.paths = self.server.getsockname()[1], other, []

    def run(self):
        while True:
            try:
                connection, _ = self.server.accept()
            except OSError:
                return
            with connection:
                head = b""
                while b"\r\n\r\n" not in head:
                    chunk = connection.recv(4096)
                    if not chunk:
                        break
                    head += chunk
                path = head.split(b" ")[1].decode()
                self.paths.append(path)
                if path.startswith("/cb"):
                    where = f"http://localhost:{self.other or self.port}/done"
                    connection.sendall(f"HTTP/1.1 302 Found\r\nLocation: {where}\r\nContent-Length: 0\r\n\r\n".encode())
                else:
                    connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 4\r\n\r\ndone")

    def close(self):
        self.server.close()


def _oauth_op(port, **extra):
    return {"op": "oauth-callback", "port": port, "address": "127.0.0.1", "method": "GET", "target": "/cb?code=1",
            "host": f"127.0.0.1:{port}", "headers": {"Accept": "text/html", "Cookie": "x"}, "body": "", **extra}


def test_oauth_request(scenario):
    if scenario == "happy":
        address, port, method, target, host, headers, body = rt.oauth_request(_oauth_op(1455))
        assert (address, port, method, target, host, body) == ("127.0.0.1", 1455, "GET", "/cb?code=1",
                                                               "127.0.0.1:1455", b"")
        assert headers == {"accept": "text/html"}  # never the browser's cookies
    elif scenario == "sad":
        for change in ({"address": "192.0.2.1"}, {"port": 70000}, {"method": "PUT"}, {"host": "evil.example:1455"},
                       {"target": "//evil.example/x y"}):
            with pytest.raises(ValueError):
                rt.oauth_request({**_oauth_op(1455), **change})
    else:
        body = base64.b64encode(b"code=1").decode()
        assert rt.oauth_request(_oauth_op(1455, method="POST", body=body))[-1] == b"code=1"
        with pytest.raises(ValueError, match="too long"):
            rt.oauth_request(_oauth_op(1455, method="POST",
                                       body=base64.b64encode(b"x" * (rt.OAUTH_BODY_LIMIT + 1)).decode()))


def test_oauth_same_server(scenario):
    if scenario == "happy":
        assert rt.oauth_same_server("/success?id=1", "/auth/callback?code=1", 1455) == "/success?id=1"
        assert rt.oauth_same_server("http://localhost:1455/done", "/cb", 1455) == "/done"
    elif scenario == "sad":
        for location in ("http://127.0.0.1:1456/done", "https://127.0.0.1:1455/done", "http://evil.example:1455/",
                         "http://u@127.0.0.1:1455/", None, "a b"):
            assert rt.oauth_same_server(location, "/cb", 1455) is None
    else:
        assert rt.oauth_same_server("done", "/auth/cb", 1455) == "/auth/done"  # relative to the path
        assert rt.oauth_same_server("http://[::1]:1455", "/cb", 1455) == "/"


def test_oauth_callback(scenario):
    if scenario == "happy":
        agent = _OAuthAgent()
        agent.start()
        try:
            answer = rt.oauth_callback(_oauth_op(agent.port))
            assert answer["status"] == 200 and base64.b64decode(answer["body"]) == b"done"
            assert agent.paths == ["/cb?code=1", "/done"] and answer["followed"] == ["/done"]
        finally:
            agent.close()
    elif scenario == "sad":
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        with pytest.raises(ValueError, match="did not answer"):
            rt.oauth_callback(_oauth_op(port))
    else:
        agent = _OAuthAgent(other=1)  # a redirect to another port: returned, never followed
        agent.start()
        try:
            answer = rt.oauth_callback(_oauth_op(agent.port))
            assert answer["status"] == 302 and answer["location"] == "http://localhost:1/done"
            assert agent.paths == ["/cb?code=1"]
        finally:
            agent.close()


def test_oauth_answer(scenario):
    ours, theirs = socket.socketpair()
    try:
        if scenario == "happy":
            agent = _OAuthAgent()
            agent.start()
            try:
                rt.oauth_answer(ours, _oauth_op(agent.port))
                answer = json.loads(theirs.makefile().readline())
                assert answer["ok"] is True and answer["status"] == 200
            finally:
                agent.close()
        elif scenario == "sad":
            rt.oauth_answer(ours, _oauth_op(1455, address="10.0.0.1"))
            answer = json.loads(theirs.makefile().readline())
            assert answer == {"ok": False, "error": "only the sandbox's loopback (127.0.0.1, ::1 or localhost) is "
                                                    "reached"}
        else:
            theirs.close()  # the human's command went away meanwhile: nothing raised, its copy closed
            rt.oauth_answer(ours, _oauth_op(0))
            assert ours.fileno() == -1
    finally:
        for sock in (ours, theirs):
            sock.close()


def test_phone_run_end(scenario, monkeypatch):
    """The end of a run to the phone channels (sandbox-ai notify): run-ended for a good end or a stop, run-failed
    otherwise; not for a probe or an MCP server's sandbox; a failing approvals module never ends the cleanup."""
    told, finished = [], []
    fake = SimpleNamespace(phone=lambda event, what, detail=None, run=None: told.append((event, what, run)),
                           phone_module=lambda: SimpleNamespace(finish=lambda seconds: finished.append(seconds)))
    monkeypatch.setattr(s, "load_approvals_module", lambda: fake)
    a = SimpleNamespace(probe=False, mcp_socket_dir=None, helper_of=None, start_name="brisk-otter", run_id="r1")
    if scenario == "happy":
        assert s.phone_run_end(a, 0, 600) == "run-ended"
        assert s.phone_run_end(a, 130, 5) == "run-ended"  # Ctrl-C, a stop
        assert s.phone_run_end(a, None, 5, KeyboardInterrupt()) == "run-ended"
        assert told[0] == ("run-ended", "the run ended with exit status 0 after 10 min", "brisk-otter")
        assert finished == [5, 5, 5]
    elif scenario == "sad":
        assert s.phone_run_end(a, 1, 600) == "run-failed"
        assert s.phone_run_end(a, None, 1, RuntimeError("podman failed")) == "run-failed"
        assert told[-1] == ("run-failed", "the run failed", "brisk-otter")

        def broken():
            raise OSError("gone")
        monkeypatch.setattr(s, "load_approvals_module", broken)
        assert s.phone_run_end(a, 1, 600) is None
    else:
        for other in (SimpleNamespace(probe=True), SimpleNamespace(probe=False, mcp_socket_dir="/x"),
                      SimpleNamespace(probe=False, helper_of="lead")):
            assert s.phone_run_end(other, 0, 1) is None
        assert told == [] and finished == []
        monkeypatch.setattr(s, "load_approvals_module", lambda: SimpleNamespace())  # an older approvals.py
        assert s.phone_run_end(a, 0, 1) is None
        # A scheduled run (sandbox-ai schedule sets SANDBOX_AI_SCHEDULE): the schedule tells its end itself, with its
        # summary - not twice.
        monkeypatch.setattr(s, "load_approvals_module", lambda: fake)
        monkeypatch.setenv("SANDBOX_AI_SCHEDULE", "nightly")
        assert s.phone_run_end(a, 1, 600) is None and told == []


# --- spend: what the model requests cost, the budgets (sandbox-ai spend) ----------------------------------------------

SPEND_TABLE = json.loads((ROOT / "sandbox" / "prices.json").read_text())


def test_spend_billing(scenario):
    head = b"POST /v1/messages HTTP/1.1\r\nx-api-key: sk-ant-api03-a\r\n\r\n"
    if scenario == "happy":
        assert rt.spend_billing("api.anthropic.com", "/v1/messages", head) == "api"
        assert rt.spend_billing("chatgpt.com", "/backend-api/codex/responses", b"POST / HTTP/1.1\r\n\r\n") == \
            "subscription"
    elif scenario == "sad":  # nothing to tell by: per token, as a provider bills
        assert rt.spend_billing(None, None, None) == "api"
    else:  # an --llm server of your own costs nothing
        assert rt.spend_billing("x", "/v1/chat/completions", head, {"kind": "ollama", "scheme": "https"}) == "local"


def test_llm_credit_rule(scenario):
    if scenario == "happy":  # OpenRouter's 402, Melious' 429: a provider whose answers can say the credits are gone
        assert rt.llm_credit_rule({"host": "openrouter.ai"}, 402)[0] == "openrouter"
        assert rt.llm_credit_rule({"host": "api.melious.ai"}, 429)[1]["type"] == "billing_error"
    elif scenario == "sad":  # another status of that provider, or a provider without such a rule
        assert rt.llm_credit_rule({"host": "openrouter.ai"}, 429) is None
        assert rt.llm_credit_rule({"host": "api.mistral.ai"}, 402) is None
    else:  # no endpoint, or one that is no dict
        assert rt.llm_credit_rule(None, 402) is None and rt.llm_credit_rule("openrouter.ai", 402) is None


def test_llm_credits_reply(scenario):
    openrouter, melious = rt.LLM_CREDITS["openrouter"], rt.LLM_CREDITS["melious"]
    if scenario == "happy":  # a 402 the agents do not retry, the provider named, its own words after
        answer, text = rt.llm_credits_reply("openrouter", openrouter, b'{"error":{"message":"Insufficient credits"}}',
                                            "chat")
        assert answer.startswith(b"HTTP/1.1 402 ") and "OpenRouter" in text and text.endswith("Insufficient credits")
        assert b'"credits_used_up"' in answer
    elif scenario == "sad":  # Melious' 429 of another type is a real rate limit: passed on, not rewritten
        assert rt.llm_credits_reply("melious", melious, b'{"error":{"type":"rate_limit_error"}}', "chat") is None
    else:  # the Messages API's own error shape; control characters of the provider's words never pass
        answer, text = rt.llm_credits_reply("melious", melious,
                                            b'{"error":{"type":"billing_error","message":"no\\u001b[31m credits"}}',
                                            "messages")
        assert b'"type": "error"' in answer and "\x1b" not in text and "\u001b" not in text and "\x1b" not in repr(text)


def test_llm_provider_fields(scenario):
    mistral = {"provider": "mistral"}
    if scenario == "happy":  # Mistral's own names
        document = {"seed": 7, "max_completion_tokens": 100, "messages": []}
        assert rt.llm_provider_fields(document, mistral, "chat") == {"seed": "random_seed",
                                                                     "max_completion_tokens": "max_tokens"}
        assert document == {"random_seed": 7, "max_tokens": 100, "messages": []}
        agent = {"max_tokens": 50, "messages": []}  # OpenAI's own API: max_completion_tokens (o-series, gpt-5)
        assert rt.llm_provider_fields(agent, {"provider": "openai"}, "chat") == {"max_tokens": "max_completion_tokens"}
        assert agent == {"max_completion_tokens": 50, "messages": []}
    elif scenario == "sad":  # another provider, or the Messages API: nothing renamed
        document = {"seed": 7}
        assert rt.llm_provider_fields(document, {"provider": "openrouter"}, "chat") == {} and document == {"seed": 7}
        assert rt.llm_provider_fields(document, mistral, "messages") == {} and document == {"seed": 7}
    else:  # the provider's own name given already wins
        document = {"seed": 7, "random_seed": 1}
        assert rt.llm_provider_fields(document, mistral, "chat") == {} and document == {"random_seed": 1}


def test_llm_mistral_call_ids(scenario):
    if scenario == "happy":  # call_... becomes 9 letters and digits, the same in the call and in its answer
        document = {"messages": [{"role": "assistant", "tool_calls": [{"id": "call_abc123XYZ"}]},
                                 {"role": "tool", "tool_call_id": "call_abc123XYZ"}]}
        assert rt.llm_mistral_call_ids(document) == 2
        made = document["messages"][0]["tool_calls"][0]["id"]
        assert len(made) == 9 and made.isalnum() and document["messages"][1]["tool_call_id"] == made
    elif scenario == "sad":  # ids of Mistral's own shape stay as they are
        document = {"messages": [{"role": "tool", "tool_call_id": "AbC123xyz"}]}
        assert rt.llm_mistral_call_ids(document) == 0 and document["messages"][0]["tool_call_id"] == "AbC123xyz"
    else:  # no messages, odd entries: nothing, never an error; the same id maps alike in every request
        assert rt.llm_mistral_call_ids({}) == 0 and rt.llm_mistral_call_ids({"messages": [1, None, "x"]}) == 0
        one, two = ({"messages": [{"tool_call_id": "toolu_1"}]} for _ in range(2))
        rt.llm_mistral_call_ids(one), rt.llm_mistral_call_ids(two)
        assert one == two


def test_spend_reported(scenario):
    if scenario == "happy":  # OpenRouter's usage.cost, Melious' billing_cost: the provider's own figure counts
        assert rt.spend_reported({"cost": 0.25}, "openrouter.ai") == 0.25
        assert rt.spend_reported({"cost": 0.5}, "x", {"host": "api.melious.ai"}) == 0.5
    elif scenario == "sad":  # a host that is no reporting provider: the price table decides
        assert rt.spend_reported({"cost": 0.25}, "api.example.com") is None
    else:  # nothing reported
        assert rt.spend_reported({}, "openrouter.ai") is None and rt.spend_reported(None, "openrouter.ai") is None


def test_rate_number(scenario):
    if scenario == "happy":
        assert rt.rate_number("42.5") == 42.5 and rt.rate_number(3) == 3.0
    elif scenario == "sad":
        assert rt.rate_number("soon") is None and rt.rate_number(None) is None and rt.rate_number(True) is None
    else:  # not a number a limit can be: negative, infinite, not a number, absurd
        assert all(rt.rate_number(v) is None for v in ("-1", "inf", "nan", "1e30"))


def test_rate_reset(scenario):
    if scenario == "happy":
        assert rt.rate_reset("6m0s", 100.0) == 460.0 and rt.rate_reset("1800000000") == 1800000000.0
        assert rt.rate_reset("2027-01-15T08:00:00Z") == rt.rate_reset("2027-01-15T08:00:00+00:00")
    elif scenario == "sad":
        assert rt.rate_reset("soon") is None and rt.rate_reset(None) is None and rt.rate_reset("") is None
    else:  # milliseconds, seconds from now, a time without a zone (UTC)
        assert rt.rate_reset("1800000000000") == 1800000000.0 and rt.rate_reset("30", 1000.0) == 1030.0
        assert rt.rate_reset("2027-01-15T08:00:00") == rt.rate_reset("2027-01-15T08:00:00Z")


def test_rate_window(scenario):
    if scenario == "happy":
        window = rt.rate_window("minute", "minute", "tokens", 100, 25, resets_at=5.0)
        assert window == {"name": "minute", "bucket": "minute", "scope": "tokens", "limit": 100, "remaining": 25,
                          "used_pct": 75.0, "resets_at": 5.0}
    elif scenario == "sad":  # nothing known: the name and the bucket only
        assert rt.rate_window("5h", "window") == {"name": "5h", "bucket": "window"}
    else:  # more than the limit is used (utilisation passes 100), a limit of 0 gives no share
        assert rt.rate_window("5h", "window", used_pct=107.04)["used_pct"] == 107.0
        assert "used_pct" not in rt.rate_window("x", "minute", limit=0, remaining=0)
        assert rt.rate_window("5h", "window", used_pct=1e9)["used_pct"] == 1000.0


def test_rate_window_name(scenario):
    if scenario == "happy":
        assert [rt.rate_window_name(m) for m in (300, 10080, 43200, 1440)] == ["5h", "weekly", "monthly", "daily"]
    elif scenario == "sad":
        with pytest.raises((TypeError, ValueError)):
            rt.rate_window_name("a day")
    else:
        assert rt.rate_window_name(120) == "2h" and rt.rate_window_name(45) == "45min" and rt.rate_window_name(90.0) == "90min"


def test_rate_limit_record(scenario):
    if scenario == "happy":
        record = rt.rate_limit_record("anthropic", [("anthropic-ratelimit-unified-5h-utilization", "0.5")], now=10.0)
        assert record["kind"] == "subscription" and record["windows"][0]["used_pct"] == 50.0
        assert record["status"] == "ok" and record["seen_at"] == 10.0
    elif scenario == "sad":  # nothing to say, or headers of no shape: none, and no exception
        assert rt.rate_limit_record("anthropic", []) is None and rt.rate_limit_record("x", None) is None
        assert rt.rate_limit_record("x", [("x-ratelimit-limit-requests", "nan")]) is None
    else:  # a 429 is a limit reached whichever header says it
        record = rt.rate_limit_record("openai", [("retry-after", "20")], now=100.0, status=429)
        assert record["reached"] == ["rate limit"] and record["resets_at"] == 120.0


def test_rate_text(scenario):
    if scenario == "happy":
        assert rt.rate_text("pro") == "pro" and rt.rate_text("x" * 99, 10) == "x" * 10
    elif scenario == "sad":
        assert rt.rate_text("pro\x1b[2J\x00\n") == "pro[2J" and rt.rate_text(None) == "None"
    else:
        assert rt.rate_text("") == "" and rt.rate_text("\u202eevil") == "evil"


def test_rate_moment(scenario):
    if scenario == "happy":
        assert rt.rate_moment("6m0s", 100.0) == 460.0 and rt.rate_moment("2027-01-15T08:00:00Z", 0.0) == 1800000000.0
    elif scenario == "sad":
        assert rt.rate_moment("soon", 0.0) is None and rt.rate_moment("9999-99-99", 0.0) is None
    else:  # unbounded here (rate_reset bounds it): infinity and far years come back as they are or as none
        assert rt.rate_moment("9" * 400 + "h", 0.0) == float("inf") and rt.rate_moment("0001-01-01T00:00:00+23:00", 0.0) < 0


def test_rate_seconds(scenario):
    if scenario == "happy":
        assert rt.rate_seconds("120") == 120.0 and rt.rate_seconds("0") == 0.0
    elif scenario == "sad":
        assert rt.rate_seconds("soon") is None and rt.rate_seconds("-1") is None
    else:
        assert rt.rate_seconds(str(rt.LIMIT_HORIZON)) == rt.LIMIT_HORIZON and rt.rate_seconds(str(rt.LIMIT_HORIZON + 1)) is None


def test_limits_bare(scenario):
    if scenario == "happy":
        assert rt.limits_bare("API.Anthropic.com:443") == "api.anthropic.com" and rt.limits_bare("[::1]:443") == "::1"
    elif scenario == "sad":
        assert rt.limits_bare(None) == "" and rt.limits_bare("") == ""
    else:
        assert rt.limits_bare("::1") == "::1" and rt.limits_bare("127.0.0.1") == "127.0.0.1"


def test_limits_host(scenario):
    if scenario == "happy":
        assert rt.limits_host("api.anthropic.com:443") == "anthropic" and rt.limits_host("chatgpt.com") == "openai"
    elif scenario == "sad":
        assert rt.limits_host("") is None and rt.limits_host(None) is None
    else:
        assert rt.limits_host("api.anthropic.com.evil.example") is None and rt.limits_host("127.0.0.1:9") is None


def test_limits_provider(scenario):
    if scenario == "happy":
        assert rt.limits_provider("api.anthropic.com:443") == "anthropic" and rt.limits_provider("opencode.ai") == "opencode"
        assert rt.limits_provider("x", [], {"name": "mine", "host": "gw.example"}) == "llm:mine"
    elif scenario == "sad":
        assert rt.limits_provider("") is None and rt.limits_provider(None) is None
    else:  # by the headers' names where the host says nothing; not a lookalike host
        assert rt.limits_provider("127.0.0.1:9", [("x-codex-primary-used-percent", "1")]) == "openai"
        assert rt.limits_provider("api.anthropic.com.evil.example") != "anthropic"


def test_limits_alias(scenario):
    if scenario == "happy":
        alias = rt.limits_alias(None, [("x-api-key", "sk-secret")], "api")
        assert alias.startswith("key-") and len(alias) == 12 and "secret" not in alias
        assert rt.limits_alias({"name": "work"}, [], "api") == "work"
    elif scenario == "sad":
        assert rt.limits_alias(None, [], "api") == "key"
    else:  # a plan's token changes every hour: one alias
        assert rt.limits_alias(None, [("authorization", "Bearer sk-ant-oat01-a")], "subscription") == "login"
        assert rt.limits_alias(None, [("Authorization", "Bearer k")], "api") == rt.limits_alias(None, [("x-api-key", "k")], "api")


def test_metadata_warnings(scenario):
    if scenario == "happy":  # a cloud's metadata service named exactly: opened, and what it hands the sandbox said
        found = s.metadata_warnings([("169.254.169.254", 80)])
        assert len(found) == 1 and "169.254.169.254:80" in found[0] and "metadata service" in found[0]
    elif scenario == "sad":  # anything else, or what is no address: nothing said
        assert s.metadata_warnings([("192.0.2.10", 22), ("db.example", 5432)]) == []
    else:  # IPv6 and an IPv4-mapped one too
        assert len(s.metadata_warnings([("fd00:ec2::254", 80), ("::ffff:169.254.169.254", 80)])) == 2


def test_limits_account(scenario):
    if scenario == "happy":  # the organization Anthropic's answer names, the ChatGPT account Codex sends
        assert rt.limits_account([], [("anthropic-organization-id", " org-1 ")]) == "org-1"
        assert rt.limits_account([("chatgpt-account-id", "acct-2")], []) == "acct-2"
    elif scenario == "sad":  # none named: None, never the token
        assert rt.limits_account([("authorization", "Bearer sk-ant-oat01-a")], []) is None
        assert rt.limits_account(None, None) is None
    else:  # blank is none; a long one is cut
        assert rt.limits_account([], [("anthropic-organization-id", "   ")]) is None
        assert len(rt.limits_account([], [("anthropic-organization-id", "o" * 500)])) == 200


def test_limits_login_alias(scenario):
    if scenario == "happy":  # two accounts, two aliases, the account itself never in it
        first, second = rt.limits_login_alias("org-1"), rt.limits_login_alias("org-2")
        assert first.startswith("login-") and len(first) == 14 and first != second and "org" not in first
    elif scenario == "sad":
        assert rt.limits_login_alias(None) == "login" and rt.limits_login_alias("") == "login"
    else:  # the same account, the same alias (the poll of the central login and the proxy's answers)
        assert rt.limits_login_alias("org-1") == rt.limits_login_alias("org-1")
        assert rt.limits_alias(None, [], "subscription", account="org-1") == rt.limits_login_alias("org-1")


def test_rate_limit_reason(scenario):
    if scenario == "happy":
        body = b'{"error": {"details": {"error_code": "enforced_spend_limit_reached"}}}'
        assert rt.rate_limit_reason(body) == "spend limit"
    elif scenario == "sad":
        assert rt.rate_limit_reason(b"<html>") is None and rt.rate_limit_reason(b"") is None
    else:
        assert rt.rate_limit_reason(b'{"error": "x"}') is None and rt.rate_limit_reason(b"[1]") is None
        assert rt.rate_limit_reason(b'{"error": {"details": 5}}') is None


def test_spend_host(scenario):
    if scenario == "happy":
        assert rt.spend_host("api.anthropic.com:443") == "anthropic" and rt.spend_host("openrouter.ai") == "openrouter"
    elif scenario == "sad":
        assert rt.spend_host("github.com") is None and rt.spend_host("") is None
    else:  # not a lookalike
        assert rt.spend_host("api.anthropic.com.evil.example") is None and rt.spend_host("[::1]:8080") is None


def test_spend_provider(scenario):
    if scenario == "happy":
        assert rt.spend_provider("api.openai.com:443", "gpt-4o", SPEND_TABLE) == "openai"
    elif scenario == "sad":
        assert rt.spend_provider("10.0.0.9:8080", "who-knows", SPEND_TABLE) == "10.0.0.9"
    else:
        assert rt.spend_provider("x", None, None, {"name": "box"}) == "llm:box"


def test_spend_model_key(scenario):
    if scenario == "happy":
        assert rt.spend_model_key("anthropic/claude-sonnet-4.5") == "claude-sonnet-4-5"
    elif scenario == "sad":
        assert rt.spend_model_key(None) == ""
    else:
        assert rt.spend_model_key("models/Gemini-2.5-Pro") == "gemini-2.5-pro"
        assert rt.spend_model_key("claude-opus-4-5@20251101") == "claude-opus-4-5"


def test_spend_price(scenario):
    if scenario == "happy":
        assert rt.spend_price(SPEND_TABLE, "anthropic", "claude-haiku-4-5-20251001")[1] == "claude-haiku-4-5"
    elif scenario == "sad":
        assert rt.spend_price(SPEND_TABLE, "anthropic", "claude-haiku-4-55") is None
        assert rt.spend_price(None, "anthropic", "claude-haiku-4-5") is None
    else:  # another provider's table knows it
        assert rt.spend_price(SPEND_TABLE, "openrouter", "openai/gpt-4o-mini")[:2] == ("openai", "gpt-4o-mini")


def test_spend_tokens(scenario):
    if scenario == "happy":
        assert rt.spend_tokens("messages", {"input_tokens": 3, "cache_read_input_tokens": 5, "output_tokens": 2}) == \
            {"in": 3, "cached": 5, "write": 0, "write_1h": 0, "out": 2, "reasoning": 0}
    elif scenario == "sad":
        assert rt.spend_tokens("chat", None) == {"in": 0, "cached": 0, "write": 0, "write_1h": 0, "out": 0,
                                                 "reasoning": 0}
        assert rt.spend_tokens("chat", {"prompt_tokens": True, "completion_tokens": -1})["in"] == 0
    else:  # OpenAI counts the cached tokens within the input
        assert rt.spend_tokens("responses", {"input_tokens": 10, "cached_tokens": 4, "output_tokens": 1,
                                             "reasoning_tokens": 1}) == \
            {"in": 6, "cached": 4, "write": 0, "write_1h": 0, "out": 1, "reasoning": 1}


def test_spend_cost(scenario):
    if scenario == "happy":
        assert rt.spend_cost({"in": 1_000_000, "out": 1_000_000}, {"in": 3, "out": 15}) == 18.0
    elif scenario == "sad":
        assert rt.spend_cost({"in": 5}, None) is None and rt.spend_cost({"in": 5}, {"in": 3}) is None
    else:  # the cache's defaults: reading at the input's price, writing at 1.25 and 2 times
        assert rt.spend_cost({"cached": 10**6, "write": 2 * 10**6, "write_1h": 10**6}, {"in": 1, "out": 1}) == 4.25


def test_spend_refusal_reply(scenario):
    if scenario == "happy":
        reply = rt.spend_refusal_reply("messages", "sandbox-ai: used up")
        assert reply.startswith(b"HTTP/1.1 402 ") and json.loads(reply.split(b"\r\n\r\n")[1])["error"]["message"] == \
            "sandbox-ai: used up"
    elif scenario == "sad":
        body = json.loads(rt.spend_refusal_reply(None, "x").split(b"\r\n\r\n")[1])
        assert body["error"]["type"] == "insufficient_quota"
    else:
        reply = rt.spend_refusal_reply("chat", "ä")
        head, _, body = reply.partition(b"\r\n\r\n")
        assert b"Content-Length: %d" % len(body) in head


def test_spend_fallback_price(scenario):
    if scenario == "happy":  # the table's highest input and output prices
        assert rt.spend_fallback_price(SPEND_TABLE) == {"in": 20.0, "out": 120.0}
    elif scenario == "sad":  # no table: never below SPEND_FALLBACK
        assert rt.spend_fallback_price(None) == rt.SPEND_FALLBACK
        assert rt.spend_fallback_price({"providers": {"x": {"m": {"in": True, "out": -5}}}}) == rt.SPEND_FALLBACK
    else:  # a price of yours above it, a long prompt's too
        assert rt.spend_fallback_price({"providers": {"x": {"m": {"in": 1, "out": 2, "long": {"in": 30, "out": 200}}}}}) \
            == {"in": 30.0, "out": 200.0}


def test_spend_include_usage(scenario):
    def request(document, extra=b""):
        body = json.dumps(document).encode()
        head = (b"POST /v1/chat/completions HTTP/1.1\r\nContent-Type: application/json\r\n" + extra
                + b"Content-Length: %d\r\n\r\n" % len(body))
        return head, [(body, body)], rt.parse_head(head)[1]
    if scenario == "happy":
        head, parts, added = rt.spend_include_usage(*request({"model": "m", "stream": True}))
        body = b"".join(raw for raw, _ in parts)
        assert added and json.loads(body)["stream_options"] == {"include_usage": True}
        assert b"Content-Length: %d\r\n" % len(body) in head
    elif scenario == "sad":  # not streamed, or compressed: as it came
        for document, extra in (({"model": "m"}, b""), ({"stream": True}, b"Content-Encoding: br\r\n")):
            head, parts, headers = request(document, extra)
            assert rt.spend_include_usage(head, parts, headers)[2] is False
    else:  # asks already: unchanged
        head, parts, headers = request({"stream": True, "stream_options": {"include_usage": True}})
        found = rt.spend_include_usage(head, parts, headers)
        assert found[0] == head and list(found[1]) == parts and found[2] is False


def test_give_spend(scenario, tmp_path):
    path, owner = tmp_path / rt.SPEND_CONTROL, (os.getuid(), os.getgid())
    if scenario == "happy":
        assert rt.give_spend({"raise": 2}, path, owner) == {"raised": 2.0}
        assert rt.give_spend({"others": {"all-day": 1.5}}, path, owner) == {"raised": 2.0}
        assert json.loads(path.read_text())["others"] == {"all-day": 1.5} and path.stat().st_mode & 0o777 == 0o600
    elif scenario == "sad":
        for request in ({"raise": 0}, {"raise": "5"}, {"others": {"x": -1}}, {"others": []}):
            with pytest.raises(ValueError):
                rt.give_spend(request, path, owner)
        with pytest.raises(ValueError, match="without the connection proxy"):
            rt.give_spend({"raise": 1}, tmp_path / "missing" / "x.json")
    else:  # a damaged file starts again from nothing
        path.write_text("{")
        assert rt.give_spend({"raise": 1}, path, owner) == {"raised": 1.0}


def test_open_spend_log(scenario, tmp_path):
    if scenario == "happy":
        fd = rt.open_spend_log({"spend": "spend-20261117-100000-r.jsonl"}, tmp_path)
        os.write(fd, b"{}\n")
        os.close(fd)
        assert (tmp_path / "spend-20261117-100000-r.jsonl").stat().st_mode & 0o777 == 0o600
    elif scenario == "sad":
        assert rt.open_spend_log({"spend": "../x.jsonl"}, tmp_path) is None
        assert rt.open_spend_log(None, tmp_path) is None
    else:
        assert rt.open_spend_log({"spend": "spend-1-r.jsonl"}, tmp_path / "missing") is None


def test_budget_usd(scenario):
    if scenario == "happy":
        assert s.budget_usd("2.5") == 2.5 and s.budget_usd("$10") == 10.0 and s.budget_usd(3) == 3.0
    elif scenario == "sad":
        for value in ("-1", "x", True, "1e9"):
            with pytest.raises(argparse.ArgumentTypeError):
                s.budget_usd(value)
    else:
        assert s.budget_usd("0") == 0.0


def test_run_budget(scenario):
    a = s.parse_args(["claude", "--budget", "4"] if scenario == "happy" else ["claude"])
    if scenario == "happy":
        a.budget_default = 9
        assert s.run_budget(a) == (4.0, "--budget")
    elif scenario == "sad":
        assert s.run_budget(a) == (None, None)
    else:
        a.budget_default = 9
        assert s.run_budget(a)[0] == 9


def test_check_budget(scenario):
    """--budget needs the connection proxy (it prices each model request and refuses the one past the budget):
    with --no-proxy it held nothing, without a word (review 3x-3)."""
    if scenario == "happy":
        s.check_budget(s.parse_args(["claude", "--budget", "4"]))
        s.check_budget(s.parse_args(["claude", "--no-proxy"]))  # no budget: nothing to hold
    elif scenario == "sad":
        with pytest.raises(ValueError, match="--budget needs the connection proxy.*drop --no-proxy"):
            s.check_budget(s.parse_args(["claude", "--budget", "4", "--no-proxy"]))
    else:
        s.check_budget(s.parse_args(["claude", "--budget", "4", "--no-proxy", "--offline"]))  # nothing to spend


def test_spend_next_end(scenario):
    """The proxy's next end of a day's or month's period (SpendMeter.roll): a month steps by that month's days."""
    from datetime import datetime
    rt = s.RUNTIME
    if scenario == "happy":
        start = datetime(2026, 12, 1).timestamp()
        assert abs(rt.spend_next_end(start, "month", start + 10) - datetime(2027, 1, 1).timestamp()) <= 3600
        assert rt.spend_next_end(start, "day", start + 10) == start + 86400
    elif scenario == "sad":
        assert rt.spend_next_end(1000.0, None, 2000.0) is None and rt.spend_next_end(1000.0, "week", 2000.0) is None
    else:  # several periods passed (a long sleep): the first end after now
        start = datetime(2027, 1, 1).timestamp()
        end = rt.spend_next_end(start, "month", datetime(2027, 3, 15).timestamp())
        assert abs(end - datetime(2027, 4, 1).timestamp()) <= 3600
        assert rt.spend_next_end(start, "day", start + 3 * 86400 + 5) == start + 4 * 86400


def test_load_session_login_module(scenario, tmp_path):
    module = s.load_session_login_module()
    if scenario == "happy":
        assert module is s.load_session_login_module() and module.launcher().AUTH_TARGETS is s.AUTH_TARGETS
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no login"):
            module.read_login(tmp_path, "goose")
    else:
        assert set(module.AGENTS) <= set(s.AUTH_TARGETS) and not set(module.AGENTS) & set(s.NO_LOGIN_AGENTS)


def test_load_claude_token_module(scenario, tmp_path, monkeypatch):
    """claude_token.py once, with this launcher: --auth-setup-token's checks, its proxy entry and placeholder."""
    module = s.load_claude_token_module()
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    if scenario == "happy":
        assert module is s.load_claude_token_module() and module.launcher().AUTH_TARGETS is s.AUTH_TARGETS
        module.keep("fake-setup-token-0123456789abcdef")
        a = s.parse_args(["claude", "--auth-setup-token"])
        assert module.start_env(a) == {"CLAUDE_CODE_OAUTH_TOKEN": module.placeholder(module.stored()["fingerprint"])}
        assert [entry["host"] for entry in module.start_keys(a)] == ["api.anthropic.com"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no Claude setup token is kept"):
            module.check_start(s.parse_args(["claude", "-st"]))
    else:
        assert module.start_env(s.parse_args(["claude"])) == {} and module.start_keys(s.parse_args(["claude"])) == []


def test_load_spend_module(scenario):
    module = s.load_spend_module()
    if scenario == "happy":
        assert module is s.load_spend_module() and module._modules["runtime"] is s.RUNTIME
    elif scenario == "sad":
        assert not hasattr(module, "nonexistent")
    else:
        assert module.PRICES.name == "prices.json"


def test_spend_config(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = s.parse_args(["claude", "--budget", "3"])
    a.run_id, a.workspace = "r1", str(tmp_path)
    if scenario == "happy":
        config = s.spend_config(a)
        assert config["run"] == "r1" and config["budgets"][0]["usd"] == 3.0 and config["agent"] == "claude"
        assert config["project_key"] == s.default_log_dir(tmp_path).name and a.spend_budgets == config["budgets"]
    elif scenario == "sad":  # a damaged spend.json stops the start: its limits could not hold
        (tmp_path / "cfg" / "sandbox-ai").mkdir(parents=True)
        (tmp_path / "cfg" / "sandbox-ai" / "spend.json").write_text("{")
        with pytest.raises(ValueError, match="fix or remove it"):
            s.spend_config(a)
    else:
        a.budget = None
        assert s.spend_config(a)["budgets"] == []


def test_spend_plan(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    if scenario == "happy":
        plan = s.spend_plan(s.parse_args(["claude", "--budget", "1"]))
        assert plan["budget"] == 1.0 and plan["counted"] and plan["file"] == "spend-TIME-RUN.jsonl"
    elif scenario == "sad":
        assert s.spend_plan(s.parse_args(["claude", "--no-proxy"]))["counted"] is False
    else:
        (tmp_path / "cfg" / "sandbox-ai").mkdir(parents=True)
        (tmp_path / "cfg" / "sandbox-ai" / "spend.json").write_text("[]")
        assert s.spend_plan(s.parse_args(["claude"]))["limits"][0].startswith("unreadable")


def test_start_spend_watch(scenario, tmp_path):
    a = s.parse_args(["claude"])
    a.log_dir, a.run_id = tmp_path, "r1"
    if scenario == "happy":
        a.spend_log_name, a.spend_budgets = "spend-1-r1.jsonl", [{"id": "run", "scope": "run", "usd": 1}]
        watch = s.start_spend_watch(a)
        assert watch is not None and watch.thread.is_alive()
        watch.stop()
        assert not watch.thread.is_alive()
    elif scenario == "sad":  # no budget: nothing to warn of
        a.spend_log_name, a.spend_budgets = "spend-1-r1.jsonl", []
        assert s.start_spend_watch(a) is None
    else:  # no spend log (no proxy)
        assert s.start_spend_watch(a) is None


def test_load_limits_module(scenario):
    module = s.load_limits_module()
    if scenario == "happy":
        assert module is s.load_limits_module() and module._modules["runtime"] is s.RUNTIME
    elif scenario == "sad":
        assert not hasattr(module, "nonexistent")
    else:
        assert module.EVENTS_FILE == "limits-events.jsonl" and module.DEFAULT_SETTINGS["passive"] is True


def test_usage_limits_settings(scenario):
    a = s.parse_args(["claude"])
    if scenario == "happy":
        a.usage_limits_default = {"warn": 90, "poll": ["or"]}
        found = s.usage_limits_settings(a)
        assert found["warn"] == 90 and found["poll"] == ["or"] and found["passive"] is True
    elif scenario == "sad":  # a damaged default counts as the built-in values (the start refused it earlier)
        a.usage_limits_default = {"warn": 0}
        assert s.usage_limits_settings(a)["warn"] == 80
    else:  # none given
        assert s.usage_limits_settings(a) == s.load_limits_module().settings(None)


def test_start_limits_watch(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a = s.parse_args(["claude"])
    a.log_dir, a.run_id = tmp_path, "r1"
    if scenario == "happy":
        a.spend_log_name = "spend-1-r1.jsonl"
        watch = s.start_limits_watch(a)
        assert watch is not None
        watch.stop()
    elif scenario == "sad":  # the setting off: the proxy reads nothing, nothing is watched
        a.spend_log_name, a.usage_limits_default = "spend-1-r1.jsonl", {"passive": False}
        assert s.start_limits_watch(a) is None
    else:  # no spend log (no proxy)
        assert s.start_limits_watch(a) is None



# --- the workspace checkpoints (checkpoints.py): the launcher's part --------------------------------------------------

def test_checkpoint_minutes(scenario):
    if scenario == "happy":
        assert s.checkpoint_minutes("15") == 15 and s.checkpoint_minutes(" 0 ") == 0
    elif scenario == "sad":
        with pytest.raises(argparse.ArgumentTypeError, match="no number of minutes"):
            s.checkpoint_minutes("soon")
    else:
        assert s.checkpoint_minutes(str(s.CHECKPOINT_EVERY_LIMIT)) == s.CHECKPOINT_EVERY_LIMIT
        assert s.CHECKPOINT_EVERY_LIMIT == s.load_checkpoints_module().EVERY_LIMIT
        with pytest.raises(argparse.ArgumentTypeError, match="between 0"):
            s.checkpoint_minutes(str(s.CHECKPOINT_EVERY_LIMIT + 1))


def test_load_checkpoints_module(scenario):
    module = s.load_checkpoints_module()
    if scenario == "happy":
        assert module is s.load_checkpoints_module() and callable(module.take)
    elif scenario == "sad":  # a wrong value of your defaults is refused by the launcher's check of the file
        with pytest.raises(ValueError, match="checkpoint_gb"):
            module.check_setting("checkpoint_gb", -1, "defaults.json")
    else:
        assert set(s.CHECKPOINT_KEYS) == set(module.SETTINGS) and set(s.CHECKPOINT_KEYS) <= s.DEFAULTS_KEYS


def test_checkpoint_key(scenario):
    a = s.parse_args(["claude"])
    a.run_id = "claude-1234"
    if scenario == "happy":
        a.start_key = "web"
        assert s.checkpoint_key(a) == "web"
    elif scenario == "sad":  # no kept start: the run's own id
        assert s.checkpoint_key(a) == "claude-1234"
    else:
        a.start_id = "sess"  # a session's supervisor
        assert s.checkpoint_key(a) == "sess"


def test_checkpoint_plan(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    ws, data = tmp_path / "ws", tmp_path / "data"
    ws.mkdir()
    data.mkdir()
    if scenario == "happy":
        a = s.parse_args(["claude", "-w", str(ws), "--mount", f"{data}:/mnt/data:rw", "--checkpoint-mounts",
                          "--checkpoint-every", "10"])
        plan = s.checkpoint_plan(a)
        assert [r["sandbox"] for r in plan["roots"]] == ["/work", "/mnt/data"] and plan["every"] == 10
        assert plan["start"] and plan["project"] == str(ws.resolve())
        assert plan["store"].startswith(str(tmp_path / "state/sandbox-ai/checkpoints/ws-"))
        assert Path(plan["store"]).parent.parent.resolve() in s.sandbox_ai_folders(), "sandbox-ai's own: never mounted"
    elif scenario == "sad":
        assert s.checkpoint_plan(s.parse_args(["claude", "-w", str(ws), "--workspace-ro"])) is None
        assert s.checkpoint_plan(s.parse_args(["claude", "-w", str(ws), "--no-checkpoint"])) is None
        a = s.parse_args(["claude", "-w", str(ws)])
        a.checkpoint_defaults = {"checkpoint_start": False}
        assert s.checkpoint_plan(a) is None
    else:
        a = s.parse_args(["claude", "-w", str(ws), "--no-checkpoint", "--checkpoint-every", "5",
                          "--mount", f"{data}:/mnt/data:rw"])
        plan = s.checkpoint_plan(a)
        assert plan["start"] is False and plan["every"] == 5 and len(plan["roots"]) == 1, "no mounts unasked"
        a.remote_mounts = [{"point": str(ws)}]  # a remote folder's mount point: not held
        assert s.checkpoint_plan(a) is None


def test_start_checkpoint(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "file").write_text("mine")
    a = s.parse_args(["claude", "-w", str(ws)] + (["--no-checkpoint"] if scenario == "sad" else []))
    a.run_id, a.start_name, a.start_key = "claude-1", "web", "web"
    pending = s.start_checkpoint(a)
    if scenario == "sad":
        assert pending is None and a.checkpoint_plan is None
        return
    meta = pending.finish()
    assert meta["kind"] == "start" and meta["start"] == "web" and meta["files"] == 1
    if scenario == "edge":  # a second start: the unchanged file is not read again
        again = s.start_checkpoint(a).finish()
        assert again["new_bytes"] == 0 and again["id"] != meta["id"]


def test_checkpoint_ready(scenario, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "file").write_text("mine")
    options = ["claude", "-w", str(ws)] + (["--checkpoint-every", "60"] if scenario == "edge" else [])
    a = s.parse_args(options)
    a.run_id, a.start_name, a.start_key = "claude-1", "web", "web"
    if scenario == "sad":  # the checkpoint failed: said, the start goes on without
        s.start_checkpoint(a)
        a.checkpoint_pending.error = OSError("disk full")
        a.checkpoint_pending.thread.join()
        a.checkpoint_pending.error = OSError("disk full")
        assert s.checkpoint_ready(a) is None
        assert "no checkpoint of the workspaces at this start (disk full)" in capsys.readouterr().err
        return
    s.start_checkpoint(a)
    with contextlib.ExitStack() as cleanup:
        meta = s.checkpoint_ready(a, cleanup)
        assert "sandbox-ai checkpoint restore web" in capsys.readouterr().err
        record = json.loads((tmp_path / "state/sandbox-ai/checkpoints/runs/web.json").read_text())
        assert record["checkpoint"] == meta["id"] and record["roots"][0]["host"] == str(ws.resolve())
        if scenario == "edge":
            assert a.checkpoint_periodic.thread.is_alive()
    if scenario == "edge":
        assert not a.checkpoint_periodic.thread.is_alive(), "stopped with the run"
    assert s.checkpoint_ready(s.parse_args(["claude", "-w", str(ws), "--no-checkpoint"])) is None


def test_load_updates_module(scenario):
    module = s.load_updates_module()
    if scenario == "happy":
        assert module is s.load_updates_module() and module.DEFAULT_MODE == "notify"
        module.check_setting("update_mode", "auto", "defaults.json")
        module.check_setting("update_window", "02:00-04:30", "defaults.json")
    elif scenario == "sad":  # a wrong value of your defaults is refused by the launcher's check of the file
        with pytest.raises(ValueError, match="update_mode"):
            module.check_setting("update_mode", "always", "defaults.json")
        with pytest.raises(ValueError, match="update_window"):
            module.check_setting("update_window", "3am", "defaults.json")
        with pytest.raises(ValueError, match="plain http"):
            module.check_setting("update_source", "http://example.org/o/r", "defaults.json")
    else:
        assert set(s.UPDATE_KEYS) == set(module.KEYS) and set(s.UPDATE_KEYS) <= s.DEFAULTS_KEYS
        with pytest.raises(ValueError, match="at least 15 minutes"):
            module.check_setting("update_window", "03:00-03:10", "defaults.json")


def test_checker_env(scenario, tmp_path, monkeypatch):
    """The privacy checkers' environment: PUSH_CHECK_DIR made anew, empty and 0700, as their TMPDIR."""
    folder = tmp_path / "push-check"
    monkeypatch.setattr(rt, "PUSH_CHECK_DIR", folder)
    if scenario == "happy":
        env = rt.checker_env()
        assert env["TMPDIR"] == str(folder) and env["HOME"] == "/nonexistent" and folder.stat().st_mode & 0o777 == 0o700
    elif scenario == "sad":
        folder.mkdir(mode=0o755)
        (folder / "left-by-someone").write_text("x")
        rt.checker_env()
        assert list(folder.iterdir()) == [] and folder.stat().st_mode & 0o777 == 0o700
    else:
        monkeypatch.setattr(rt, "PUSH_CHECK_DIR", tmp_path / "a" / "b" / "c")
        assert rt.checker_env()["TMPDIR"].endswith("/a/b/c") and (tmp_path / "a/b/c").is_dir()
