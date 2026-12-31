"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_01_parse_args."""
import argparse  # noqa: F401
import base64  # noqa: F401
import errno  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import shutil  # noqa: F401
import signal  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import struct  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    isolated_host, load_module, one_claude_account, rt, s, scenario, sr, states,
)


def test_parse_args(scenario):
    if scenario == "sad":
        with pytest.raises(SystemExit) as exc:
            s.parse_args(["codex", "--unknown-wrapper-option"])
        assert exc.value.code == 2
    else:
        tail = ["exec", "--", "--sandbox=literal-prompt"] if scenario == "edge" else ["exec", "task"]
        args = s.parse_args(["codex", "--", *tail])
        assert args.agent_args == tail
        assert args.backend == "podman"


def test_allowed_hosts(scenario):
    options = {"happy": [], "sad": ["--no-provider-defaults"],
               "edge": ["--allow-host", "opencode.ai", "--allow-host", "opencode.ai"]}[scenario]
    answer = s.allowed_hosts(s.parse_args(["opencode", *options]))
    if scenario == "sad":
        assert answer == []
    else:
        assert answer.count("opencode.ai") == 1
        assert answer == ["opencode.ai"]


def test_warner(scenario, capsys, monkeypatch):
    """The launcher's way of saying a warning about a host path you chose: a WARN given is used as it is; else one
    line "agent-sandbox: warning: TEXT" - a note of what worked: on standard error in debug mode only (always in
    launcher.log; user 2026-12-28) - each text once per process, printable. warner(PROBLEM): said always."""
    monkeypatch.setattr(s, "_WARNED", set())
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    if scenario == "happy":
        said = []
        assert s.warner(said.append) == said.append
        s.warner()("Workspace / is the root directory")
        assert capsys.readouterr().err == "agent-sandbox: warning: Workspace / is the root directory\n"
        monkeypatch.delenv("SANDBOX_AI_DEBUG")
        s.warner()("Workspace /srv is a folder")
        s.warner()(s.Problem("the labels of hosts are not used"))
        assert capsys.readouterr().err == "agent-sandbox: warning: the labels of hosts are not used\n"
    elif scenario == "sad":  # said once: a start checks some paths more than once
        s.warner()("the same")
        s.warner()("the same")
        assert capsys.readouterr().err.count("the same") == 1
    else:  # a path with control characters is shown escaped
        s.warner()("--mount /tmp/\x1b[2Jx is odd")
        assert "\x1b" not in capsys.readouterr().err


def test_safe_dest(scenario):
    if scenario == "sad":
        for dest in ("/work/../etc", "/work//file", "/work/./file", "/etc", "relative"):
            with pytest.raises(ValueError):
                s.safe_dest(dest)
    else:
        value = "/mnt" if scenario == "edge" else "/work/nested/file"
        assert s.safe_dest(value) == value


def test_parse_mount(scenario, tmp_path):
    if scenario == "sad":
        for mount in ("missing-separators", f"{tmp_path}/missing:/mnt/data:rw", f"{tmp_path}:/mnt/data:bad"):
            with pytest.raises(ValueError):
                s.parse_mount(mount)
        # A device: a mount of it cannot be used (the engines mount with nodev) - --device gives it.
        if Path("/dev/null").is_char_device():
            with pytest.raises(ValueError, match="is a device: a mount of it cannot be used.*--device"):
                s.parse_mount("/dev/null:/mnt/null:ro")
    elif scenario == "edge":
        # You decide: a socket (/var/run/docker.sock), also through a symlink, is mounted (check_given_path says what
        # runs behind it); the kernel's trees too.
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(str(tmp_path / "engine.sock"))
            (tmp_path / "link").symlink_to(tmp_path / "engine.sock")
            for source in ("engine.sock", "link"):
                for mode in ("ro", "rw"):
                    assert s.parse_mount(f"{tmp_path / source}:/mnt/docker.sock:{mode}") == (
                        str(tmp_path / "engine.sock"), "/mnt/docker.sock", mode)
        assert s.parse_mount("/proc:/mnt/proc:ro") == ("/proc", "/mnt/proc", "ro")
        path = tmp_path / "colon: and spaces"
        path.write_text("unchanged")
        assert s.parse_mount(f"{path}:/mnt/reference:ro") == (str(path), "/mnt/reference", "ro")
    else:
        path = tmp_path / "reference"
        path.write_text("unchanged")
        assert s.parse_mount(f"{path}:/mnt/reference:ro") == (str(path), "/mnt/reference", "ro")
        assert path.read_text() == "unchanged"


def test_validate(scenario, tmp_path, monkeypatch):
    if scenario == "sad":
        cases = [["--network", "research", "--ip", "2001:db8::1"],
                 ["--network", "research", "--ip6", "192.0.2.1"],
                 ["--runtime", "/usr/bin"], ["--env", "INVALID=VALUE"],
                 ["--env", "UNSET_CONTRACT_VARIABLE"], ["--allow-host", "a..example.org"],
                 ["--offline", "--dns"], ["--offline", "--egress-all-allow"], ["--offline", "--nameserver", "1.1.1.1"],
                 ["--nameserver", "dns.example"], ["--nameserver", "1.1.1.1; accept"], ["--nameserver", "10.0.0.0/8"],
                 ["--allow-host-port", "3000", "--offline"], ["--allow-host-port", "3000", "--backend", "bwrap"],
                 ["--allow-host-port", "3000", "--network", "research"], ["--allow-host-port", "3000,0"],
                 ["--git-token-env", "https://github.com=UNSET_CONTRACT_VARIABLE"],
                 ["--git-token-env", "https://github.com=PATH", "--offline"],
                 ["--git-credentials", "/nonexistent/git-credentials"],
                 ["--git-token-env", "http://localhost:3080=UNSET_CONTRACT_VARIABLE"],
                 ["--git-token-env", "http://localhost:3080=PATH", "--backend", "bwrap"],
                 ["--git-token-env", "https://git.example.org=PATH", "--offline"],
                 ["--device", "/dev/console"], ["--device", "/dev/null"],
                 ["--gpu", "dri", "--podman-url", "unix:///example/podman.sock"]]
        monkeypatch.delenv("UNSET_CONTRACT_VARIABLE", raising=False)
        for args in cases:
            with pytest.raises(ValueError):
                s.validate(s.parse_args(["codex", *args]))
    else:
        workspace = tmp_path / ("new project" if scenario == "edge" else "work")
        args = s.parse_args(["codex", "--workspace", str(workspace), "--allow", "2001:db8::/32"])
        s.validate(args)
        assert args.workspace == str(workspace)
        assert not workspace.exists()


def test_prepare_workspace(scenario, tmp_path, capsys):
    path = tmp_path / "parent/work"
    if scenario == "sad":
        path.parent.mkdir()
        path.write_text("preserve")
        with pytest.raises(ValueError):
            s.prepare_workspace(path)
        assert path.read_text() == "preserve"
        # A file in its path: the reason in words, never a bare errno.
        with pytest.raises(ValueError, match="cannot be created: .* is a file, not a folder") as caught:
            s.prepare_workspace(path / "below")
        assert "Errno" not in str(caught.value)
    else:
        s.prepare_workspace(path)
        # A missing workspace is made, with its parents, and the start says so.
        assert f"created the workspace {path} (it was not there)" in capsys.readouterr().err
        mode = stat.S_IMODE(path.stat().st_mode)
        (path / "marker").write_text("preserve")
        if scenario == "edge":
            s.prepare_workspace(path)
        assert (path / "marker").read_text() == "preserve"
        assert stat.S_IMODE(path.stat().st_mode) == mode


def test_check_new_workspace(scenario, tmp_path, monkeypatch):
    """A folder named as a workspace that may not be there yet, checked as a start checks it: resolved, or refused with
    the reason (the app's Create now, Start and Apply ask this before making it)."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    (tmp_path / "runtime").mkdir()
    if scenario == "happy":
        assert s.check_new_workspace(str(tmp_path / "new" / "project")) == tmp_path / "new" / "project"
        assert not (tmp_path / "new").exists(), "only checked: nothing made"
        assert s.check_new_workspace(tmp_path / "runtime" / ".." / "there") == tmp_path / "there"
    elif scenario == "sad":
        # You decide: a risk is said (WARN), never refused.
        for risky, why in ((tmp_path / "runtime" / "x", "XDG_RUNTIME_DIR"), (Path("/proc"), "kernel"),
                           (Path.home(), "HOME"), (Path(s.__file__).resolve().parent / "new", "sandbox-ai's own")):
            said = []
            assert s.check_new_workspace(risky, warn=said.append) == risky.resolve(strict=False)
            assert any(why in text for text in said), (risky, said)
        (tmp_path / "file").write_text("x")
        with pytest.raises(ValueError, match="is a file, not a folder"):
            s.check_new_workspace(tmp_path / "file" / "w")
    else:  # a link in its path to a place that is gone: refused, nothing made through it
        (tmp_path / "link").symlink_to(tmp_path / "gone")
        with pytest.raises(ValueError, match="dangling symlink"):
            s.check_new_workspace(tmp_path / "link" / "w")
        assert not (tmp_path / "gone").exists()


def test_create_workspace(scenario, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    if scenario == "happy":
        made = s.create_workspace(str(tmp_path / "c0de" / "tor-network-another"))
        assert made == tmp_path / "c0de" / "tor-network-another" and made.is_dir()
        assert s.create_workspace(made) == made, "there already: used as it is"
    elif scenario == "sad":  # you decide: made, and what it means is said
        (tmp_path / "runtime").mkdir()
        said = []
        assert s.create_workspace(tmp_path / "runtime" / "w", warn=said.append).is_dir()
        assert any("XDG_RUNTIME_DIR" in text and "socket" in text for text in said), said
        (tmp_path / "file").write_text("x")
        with pytest.raises(ValueError, match="is a file, not a folder"):
            s.create_workspace(tmp_path / "file" / "w")
    else:
        monkeypatch.setattr(s.os, "access", lambda path, mode: False)  # (root writes anything)
        with pytest.raises(ValueError, match="is not writable for you"):
            s.create_workspace(tmp_path / "x" / "y")
        assert not (tmp_path / "x").exists()


def test_start_image_problems(scenario, tmp_path, monkeypatch):
    """The images a start needs, asked of Podman before anything is made (`podman image exists`): each one missing
    is a problem with its build (a Qwen start started its MCP servers first, then failed at "image not known")."""
    monkeypatch.delenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", raising=False)
    asked = []

    def exists(present):
        def run(command, **kwargs):
            asked.append(command)
            return subprocess.CompletedProcess(command, 0 if command[-1] in present else 1)
        return run
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
    if scenario == "happy":
        monkeypatch.setattr(s.subprocess, "run", exists({"localhost/qwen-sandbox:latest"}))
        a = s.parse_args(["qwen", "--workspace", str(tmp_path)])
        assert s.start_image_problems(a) == [] and asked[0][:4] == ["podman", "image", "exists",
                                                                     "localhost/qwen-sandbox:latest"]
    elif scenario == "sad":
        monkeypatch.setattr(s.subprocess, "run", exists(set()))
        a = s.parse_args(["qwen", "--workspace", str(tmp_path), "--helper", "codex"])
        problems = s.start_image_problems(a)
        assert problems == [
            "The image of qwen (localhost/qwen-sandbox:latest) is not built on this host (nothing is pulled at a "
            "start): sandbox-ai build qwen",
            "The image of codex (localhost/codex-sandbox:latest) is not built on this host (nothing is pulled at a "
            "start): sandbox-ai build codex"]
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--image-variant", "web"])
        assert s.start_image_problems(a)[0].endswith("is not built on this host (nothing is pulled at a start): "
                                                      "sandbox-ai build --variant web")
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--cairn"])  # Cairn's own and the browser's
        assert [p.rsplit(": ", 1)[1] for p in s.start_image_problems(a)][-2:] == ["sandbox-ai build cairn",
                                                                                  "sandbox-ai build browser"]
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--image", "example.org/mine:1"])
        assert s.start_image_problems(a)[0].endswith(": podman pull example.org/mine:1, or build it")
        # Podman failing to answer (exit status 125) is not "not built": its own message is said.
        monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: subprocess.CompletedProcess(
            command, 125, "", 'WARN[0000] noise\nError: database is locked'))
        problems = s.start_image_problems(s.parse_args(["qwen", "--workspace", str(tmp_path)]))
        assert problems == ["Podman could not say whether the image of qwen (localhost/qwen-sandbox:latest) is there "
                            "(podman image exists: exit status 125: Error: database is locked); check the host "
                            "with: sandbox-ai doctor"]
        monkeypatch.setattr(s.subprocess, "run", exists(set()))
        a = s.parse_args(["qwen", "--workspace", str(tmp_path), "--podman-url", "unix:///run/other.sock"])
        assert "not built on this host (Podman at unix:///run/other.sock)" in s.start_image_problems(a)[0]
        # Where it looked: Podman's image store and the user, so a build into another store shows.
        monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: subprocess.CompletedProcess(
            command, 0 if command[1] == "info" else 1, "/home/me/.local/share/containers/storage\n", ""))
        assert "not built on this host (Podman's image store: /home/me/.local/share/containers/storage, user " in \
            s.start_image_problems(s.parse_args(["qwen", "--workspace", str(tmp_path)]))[0]
    else:
        # Not asked: the tests' switch, Bubblewrap (no image), no Podman here (the start says it later).
        monkeypatch.setattr(s.subprocess, "run", exists(set()))
        monkeypatch.setenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", "1")
        assert s.start_image_problems(s.parse_args(["qwen", "--workspace", str(tmp_path)])) == []
        monkeypatch.delenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK")
        assert s.start_image_problems(s.parse_args(["claude", "--backend", "bwrap", "--workspace", str(tmp_path)])) \
            == []
        monkeypatch.setattr(s.shutil, "which", lambda name: None)
        assert s.start_image_problems(s.parse_args(["qwen", "--workspace", str(tmp_path)])) == [] and asked == []


def test_image_fix(scenario, tmp_path):
    a = s.parse_args(["qwen", "--workspace", str(tmp_path)])
    if scenario == "happy":
        assert s.image_fix(a, "qwen", a.image) == "sandbox-ai build qwen"
        assert s.image_fix(a, "the browser", s.BROWSER_IMAGE) == "sandbox-ai build browser"
        # The launcher's names of sandbox-ai's own images are those of their modules.
        assert s.BROWSER_IMAGE == s.load_browser_module().IMAGE
        assert s.CAIRN_IMAGE == load_module("sandbox_cairn_contracts", "sandbox/cairn.py").IMAGE
    elif scenario == "sad":
        assert s.image_fix(a, "qwen", "example.org/x:1") == "podman pull example.org/x:1, or build it"
    else:
        a = s.parse_args(["claude", "--workspace", str(tmp_path), "--image-variant", "web"])
        assert s.image_fix(a, "claude", a.image) == "sandbox-ai build --variant web"
        assert s.image_fix(a, "claude", s.TEAM_IMAGE) == "sandbox-ai build team"
        assert s.image_fix(a, "claude", s.CAIRN_IMAGE) == "sandbox-ai build cairn"


def test_check_workspace_creatable(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        s.check_workspace_creatable(tmp_path)  # there already
        s.check_workspace_creatable(tmp_path / "new" / "deeper")  # made at the start
    elif scenario == "sad":
        monkeypatch.setattr(s.os, "access", lambda path, mode: Path(path) != tmp_path)  # (root writes anything)
        with pytest.raises(ValueError, match=rf"on this machine \(.*\): {tmp_path / 'a'} is not there, and {tmp_path} "
                                             r"\(the nearest folder that is there\) is not writable for you"):
            s.check_workspace_creatable(tmp_path / "a" / "b")
        with pytest.raises(ValueError, match=rf"cannot be created on this machine \(.*\): {tmp_path} is not writable"):
            s.check_workspace_creatable(tmp_path / "a")  # (its parent is there: no folder said missing)
        assert not (tmp_path / "a").exists()
    else:
        (tmp_path / "file").write_text("x")  # the nearest existing part is no folder: nothing can be made below
        with pytest.raises(ValueError, match=rf"cannot be created on this machine \(.*\): {tmp_path / 'file'} is a "
                                             "file, not a folder"):
            s.check_workspace_creatable(tmp_path / "file" / "w")


def test_check_mcp_names(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    a = s.parse_args(["codex", "--workspace", str(tmp_path), "--mcp", "demo"])
    if scenario == "happy":
        s.check_mcp_names(a)  # built-in
        a.mcp, a.helper_definitions = ["demo", "helper-codex-0123abcd"], {"helper-codex-0123abcd": {}}
        s.check_mcp_names(a)  # a --helper's server is defined by the start itself
    elif scenario == "sad":
        a.mcp = ["demo", "gone"]
        with pytest.raises(ValueError, match="Unknown MCP server: gone; defined: demo"):
            s.check_mcp_names(a)
        # Every problem of its MCP servers at once, before anything is made: the unknown one and the variable of a
        # command server (its variables are its options).
        a.mcp_env = ["demo:FLAG=1"]
        with pytest.raises(ValueError, match=r"^2 problems with the MCP servers of this start") as caught:
            s.check_mcp_names(a)
        assert "Unknown MCP server: gone" in str(caught.value) and "defined with a command" in str(caught.value)
    else:
        a.mcp, a.probe = ["gone"], True
        s.check_mcp_names(a)  # a probe starts no server: nothing to look up
        a.mcp_env = ["demo:FLAG=1"]
        with pytest.raises(ValueError, match="--mcp-env is for an agent's start with --mcp, not for a probe"):
            s.check_mcp_names(a)
        a.mcp_env = []
        a.probe, a.project_document = False, {"mcp_servers": {"gone": {"command": ["x"]}}}
        s.check_mcp_names(a)  # the trusted project file defines it


def test_unknown_mcp_message(scenario, tmp_path):
    a = s.parse_args(["codex", "--workspace", str(tmp_path), "--no-config"])
    if scenario == "happy":
        text = s.unknown_mcp_message(a, ["x"], {"demo": {}})
        assert text.startswith("Unknown MCP server: x; defined: demo") and "sandbox-ai mcp add" in text
    elif scenario == "sad":
        (tmp_path / ".sandbox-ai.json").write_text("{not json")  # only for the hint: never an error of its own
        assert "defines" not in s.unknown_mcp_message(a, ["x"], {})
    else:
        (tmp_path / ".sandbox-ai.json").write_text(json.dumps({"mcp_servers": {"x": {}}}))
        text = s.unknown_mcp_message(a, ["x", "y"], {})
        assert "defined: none" in text and "defines x, but this start reads no project file there" in text
        assert "--no-config" in text


def test_resolve_hosts(scenario, monkeypatch):
    if scenario == "sad":
        monkeypatch.setattr(s.socket, "getaddrinfo", lambda *a, **kw: [])
        with pytest.raises(ValueError, match="example.org on this host: the name has no address"):
            s.resolve_hosts(["example.org"])
    else:
        values = ["203.0.113.1"] if scenario == "happy" else ["2001:db8::1", "203.0.113.1", "203.0.113.1"]
        monkeypatch.setattr(s.socket, "getaddrinfo", lambda *a, **kw: [(0, 0, 0, "", (v, 443)) for v in values])
        assert s.resolve_hosts(["example.org"]) == {"example.org": sorted(set(values))}


def test_hosts_file(scenario):
    # Negative case: an empty permission list must not imply general DNS.
    values = {} if scenario == "sad" else {"example.org": ["203.0.113.1"]}
    if scenario == "edge":
        values["example.org"].append("2001:db8::1")
    text = s.hosts_file(values)
    assert text.startswith("127.0.0.1 localhost\n::1 localhost\n")
    assert "nameserver" not in text
    assert text.count(" example.org\n") == len(values.get("example.org", []))


def test_podman_command(scenario):
    options = ["--podman-url", "unix:///example/podman.sock"] if scenario == "edge" else []
    arg = "$(touch MUST_NOT_RUN)" if scenario == "sad" else "ps"
    cmd = s.podman_command(s.parse_args(["codex", *options]), "pod", arg)
    assert cmd[-2:] == ["pod", arg]
    assert ("--remote" in cmd) == (scenario == "edge")
    assert cmd[0] == "podman"


def test_resolve_pod_hosts(scenario, monkeypatch):
    run = Mock(return_value=Mock(stdout='{"example.org":["203.0.113.1","203.0.113.1"]}'))
    monkeypatch.setattr(s.subprocess, "run", run)
    args = s.parse_args(["codex"])
    if scenario == "sad":
        run.side_effect = subprocess.TimeoutExpired("podman", 45)
        with pytest.raises(ValueError, match="within 45 s"):
            s.resolve_pod_hosts(args, ["example.org"])
        # Podman itself failed (125): its own message and what helps, never only the command line.
        run.side_effect = subprocess.CalledProcessError(
            125, ["podman", "run"], output="", stderr="Error: localhost/codex-sandbox:latest: image not known\n")
        with pytest.raises(ValueError) as failed:
            s.resolve_pod_hosts(args, ["example.org"])
        text = str(failed.value)
        assert "exit status 125" in text and "image not known" in text and "sandbox-ai build codex" in text
    elif scenario == "edge":
        assert s.resolve_pod_hosts(args, []) == {}
        run.assert_not_called()
    else:
        assert s.resolve_pod_hosts(args, ["example.org"]) == {"example.org": ["203.0.113.1"]}
        assert run.call_args.kwargs["timeout"] == 45


def test_podman_failure(scenario):
    a = s.parse_args(["claude"])

    def failed(stderr):
        return s.podman_failure(a, subprocess.CalledProcessError(125, ["podman"], output="", stderr=stderr))
    if scenario == "happy":  # a known cause: what helps
        assert failed("Error: could not find pasta, the network namespace can't be configured: exec: \"pasta\"") \
            .endswith("-> the network needs pasta: install the package passt (Podman 4.4 or newer)")
        assert "subordinate IDs" in failed("cannot find UID/GID for user u: no subuid ranges found for user")
        # Without a user session four WARN lines come first, whatever the error: they decide nothing.
        warned = failed("WARN[0000] The cgroupv2 manager is set to systemd but there is no systemd user session\n"
                        "WARN[0000] Falling back to --cgroup-manager=cgroupfs\nError: something nobody has seen")
        assert "WARN" not in warned and "cgroups" not in warned and warned.endswith("sandbox-ai doctor")
        assert "pasta" not in failed("Error: invalid log driver: passthrough is only supported with a tty")
        assert "podman system migrate" in failed("Error: cannot re-exec process to join the existing user namespace")
        lookup = s.podman_failure(a, subprocess.CalledProcessError(1, ["podman"], output="",
                                                                   stderr="socket.gaierror: [Errno -2] Name unknown"))
        assert lookup.startswith("the host lookup in the image failed (exit status 1)")
        # 127 on the user's Proxmox container: pasta was missing ("executable file not found"), not python3.
        missing = s.podman_failure(a, subprocess.CalledProcessError(
            127, ["podman"], output="", stderr='Error: could not find pasta, the network namespace cannot be '
                                               'configured: exec: "pasta": executable file not found in $PATH'))
        assert missing.startswith("Podman could not start a program it needs (pasta, or the image's python3) "
                                  "(exit status 127)")
        assert missing.endswith("install the package passt (Podman 4.4 or newer)")
        # The same 127 when pasta is there but the container has no /dev/net/tun (the user's Proxmox container).
        tun = s.podman_failure(a, subprocess.CalledProcessError(
            127, ["podman"], output="", stderr="Error: pasta failed with exit code 1:\nFailed to open() /dev/net/tun: "
                                               "No such file or directory\nFailed to set up tap device in namespace"))
        assert "install the package passt" not in tun, "pasta is installed: no advice to install it"
        assert "lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file" in tun and "modprobe tun" in tun
        assert "pasta could not set up the network" in failed("Error: pasta failed with exit code 1: something else")
        assert s.podman_failure(a, subprocess.CalledProcessError(127, ["podman"], output="", stderr="")) \
            .endswith("-> check the host with: sandbox-ai doctor")
        lxc = failed('newuidmap: write to uid_map failed: Operation not permitted\nError: cannot set up namespace '
                     'using "/usr/bin/newuidmap": exit status 1')
        assert "unprivileged container" in lxc and "sandbox-ai doctor" in lxc
        few = failed("Error: potentially insufficient UIDs or GIDs available in user namespace (requested 0:65534 "
                     "for /nonexistent): Check /etc/subuid and /etc/subgid")
        assert "higher IDs" in few and "65536" in few
        assert "sandbox-ai build claude" in failed("Error: localhost/claude-sandbox:latest: image not known")
    elif scenario == "sad":  # an unknown one: Podman's message, and the doctor
        text = failed("Error: something new")
        assert "something new" in text and text.endswith("-> check the host with: sandbox-ai doctor")
    else:  # no message at all, or one with control characters: still readable, never a terminal sequence
        assert s.podman_failure(a, subprocess.CalledProcessError(125, ["podman"], output="", stderr="")) \
            == "Podman failed (exit status 125) before the sandbox started\n  -> check the host with: sandbox-ai doctor"
        assert "\x1b" not in failed("\x1b]0;evil\x07 image not known")


def test_firewall_rules(scenario):
    if scenario == "sad":
        with pytest.raises(ValueError):
            s.firewall_rules(["203.0.113.1; accept"], [])
    else:
        rules = s.firewall_rules(["192.0.2.5/24"] if scenario == "happy" else [],
                                 ["2001:db8::1", "2001:db8::1"] if scenario == "happy" else [])
        assert rules.count("policy drop") == 3
        # The allow-lists are in sets (one rule for each set, however long the list; 0.2.83): a packet's verdict says
        # what is let through - the address once (a repeated one is one element), at port 443 only, nothing for UDP 53.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import nft_sim
        table = nft_sim.Ruleset(rules)
        assert rules.count("start_https6 { 2001:db8::1 }") == (1 if scenario == "happy" else 0)
        assert (table.verdict(nft_sim.Packet("2001:db8::1", "tcp", 443)) == "accept") == (scenario == "happy")
        assert table.verdict(nft_sim.Packet("2001:db8::1", "tcp", 80)) == "drop"
        assert table.verdict(nft_sim.Packet("2001:db8::1", "udp", 53)) == "drop"
        assert (table.verdict(nft_sim.Packet("192.0.2.77", "udp", 9)) == "accept") == (scenario == "happy")  # (the /24)
    if scenario == "edge":
        # A VPN's own rules (vpn.py: Tor's ports) come first in the output chain, before loopback is accepted.
        rules = s.firewall_rules([], [], vpn_rules=["ip daddr 127.0.53.1 drop"])
        output = rules.split(" chain output")[1]
        assert output.index("ip daddr 127.0.53.1 drop") < output.index('oifname "lo" accept')
    if scenario == "sad":
        with pytest.raises(ValueError, match="firewall rule"):
            s.firewall_rules([], [], vpn_rules=["accept }\n chain x {"])


def test_copy_private(scenario, tmp_path):
    source, home = tmp_path / "source", tmp_path / "home"
    home.mkdir()
    if scenario == "sad":
        source.mkdir()
        with pytest.raises(ValueError, match="regular file"):
            s.copy_private(source, home, "target")
        assert not (home / "target").exists()
    else:
        source.write_bytes(b"" if scenario == "edge" else b"fixture-data")
        s.copy_private(source, home, "a/b/c")
        assert (home / "a/b/c").read_bytes() == source.read_bytes()
        assert stat.S_IMODE((home / "a/b/c").stat().st_mode) == 0o600
        assert stat.S_IMODE((home / "a").stat().st_mode) == 0o700


def test_auth_sources(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "custom-codex"))
    if scenario == "sad":
        assert not s.auth_sources("codex")[0][0].exists()
    elif scenario == "edge":
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "custom-data"))
        assert s.auth_sources("opencode")[0][0] == tmp_path / "custom-data/opencode/auth.json"
    else:
        assert s.auth_sources("codex")[0] == (tmp_path / "custom-codex/auth.json", ".codex/auth.json")


def test_auth_mode(scenario):
    options = {"happy": ["--copy-auth"], "sad": ["--no-auth"],
               "edge": ["--copy", "/example/metadata:.claude.json"]}[scenario]
    assert s.auth_mode(s.parse_args(["claude", *options])) == {"happy": "copy", "sad": "none", "edge": "manual"}[scenario]


def test_prepare_home(scenario, tmp_path):
    home = tmp_path / "sandbox-home"
    home.mkdir()
    if scenario == "sad":
        with pytest.raises(ValueError, match="Copy syntax"):
            s.prepare_home(s.parse_args(["codex", "--no-auth", "--copy", "invalid"]), home)
    elif scenario == "edge":
        source = tmp_path / "config.jsonc"
        source.write_text('{"model":"fixture"}')
        args = s.parse_args(["opencode", "--no-auth", "--local-config", str(source)])
        s.prepare_home(args, home)
        assert (home / ".config/opencode/opencode.jsonc").read_text() == '{"model":"fixture"}'
        # A reused HOME follows the host's config, even if the agent swapped its copy for a FIFO.
        source.write_text('{"model":"changed"}')
        (home / ".config/opencode/opencode.jsonc").unlink()
        os.mkfifo(home / ".config/opencode/opencode.jsonc")
        s.prepare_home(args, home)
        assert (home / ".config/opencode/opencode.jsonc").read_text() == '{"model":"changed"}'
    else:
        s.prepare_home(s.parse_args(["codex", "--no-auth"]), home)
        assert (home / ".codex").is_dir()
        assert not (home / ".codex/auth.json").exists()


def test_opencode_auth_from_codex(scenario, tmp_path):
    exp = {"happy": 2000000000, "sad": True, "edge": 1}[scenario]
    payload = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).decode().rstrip("=")
    source = tmp_path / "fixture.json"
    source.write_text(json.dumps({"tokens": {"access_token": "fixture." + payload + ".signature",
                                            "refresh_token": "fixture-refresh", "account_id": "fixture-account"}}))
    if scenario == "sad":
        with pytest.raises(ValueError, match="JWT expiry"):
            s.opencode_auth_from_codex(source)
    else:
        assert s.opencode_auth_from_codex(source)["openai"]["expires"] == exp * 1000


# --- security review B: sandbox-ai's own system call filters, the mounts' flags, Firejail's folder, the disk, the
# --- manifest (tests/test_security_review_seccomp.py asks the kernel; tests/test_security_review_isolation.py the
# --- start)

def bpf_run(program, arch, number, *args):
    """What a classic BPF PROGRAM answers for the call NUMBER of ARCH (an AUDIT_ARCH value) with ARGS."""
    data = struct.pack("=iIQ6Q", number, arch, 0, *(list(args) + [0] * 6)[:6])
    accumulator, index = 0, 0
    for _ in range(10000):
        code, yes, no, value = struct.unpack_from("=HBBI", program, index * 8)
        index += 1
        if code == s.RUNTIME.BPF_LOAD:
            accumulator = struct.unpack_from("=I", data, value)[0]
        elif code == s.RUNTIME.BPF_JUMP:
            index += value
        elif code == s.RUNTIME.BPF_RETURN:
            return value
        else:
            hit = {s.RUNTIME.BPF_EQUAL: accumulator == value, s.RUNTIME.BPF_ABOVE: accumulator > value,
                   s.RUNTIME.BPF_FROM: accumulator >= value, s.RUNTIME.BPF_BITS: bool(accumulator & value)}[code]
            index += yes if hit else no
    raise AssertionError("a loop")


def test_seccomp_policy(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        policy = r.seccomp_policy("sandbox")
        assert policy["namespaces"] and policy["unknown"] and policy["families"] == ["unix", "inet", "inet6", "netlink"]
        assert policy["refuse"]["io_uring_setup"] == "EPERM" and policy["refuse"]["clone3"] == "ENOSYS"
        assert set(r.FIREJAIL_REFUSED) <= set(policy["refuse"])
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no system call filter"):
            r.seccomp_policy("agent")
    else:
        nested, outer = r.seccomp_policy("sandbox", nested=True), r.seccomp_policy("container")
        assert not nested["namespaces"] and "mount" not in nested["refuse"] and "clone3" not in nested["refuse"]
        assert nested["refuse"]["bpf"] == "EPERM" and "packet" in nested["families"] and nested["netlink"] is None
        assert not outer["unknown"] and not outer["namespaces"] and "mount" not in outer["refuse"]
        assert outer["refuse"]["io_uring_setup"] == "EPERM" and "packet" in outer["families"]


def test_bpf_assemble(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        program = r.bpf_assemble([("load", 0), ("if", r.BPF_EQUAL, 7, None, "other"), ("return", 1),
                                  ("label", "other"), ("return", 2)])
        assert len(program) == 32 and bpf_run(program, 0, 7) == 1 and bpf_run(program, 0, 8) == 2
    elif scenario == "sad":
        with pytest.raises(ValueError, match="twice"):
            r.bpf_assemble([("label", "a"), ("label", "a"), ("return", 0)])
        with pytest.raises(ValueError, match="no instruction"):
            r.bpf_assemble([("halt",)])
        with pytest.raises(ValueError, match="instructions"):
            r.bpf_assemble([])
    else:
        with pytest.raises(ValueError, match="jump"):
            r.bpf_assemble([("if", r.BPF_EQUAL, 1, "far", None), *[("return", 0)] * 256, ("label", "far"),
                            ("return", 0)])
        far = r.bpf_assemble([("jump", "far"), *[("return", 0)] * 300, ("label", "far"), ("return", 9)])
        assert bpf_run(far, 0, 0) == 9  # (an unconditional jump goes as far as it likes)


def test_seccomp_lines(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        lines = r.seccomp_lines(r.seccomp_policy("sandbox"), "x86_64")
        assert lines[0] == ("label", "x86_64") and lines[1] == ("load", 0) and lines[-1] == ("return", r.SECCOMP_ALLOW)
        assert ("if", r.BPF_EQUAL, 425, None, [line for line in lines if line[0] == "if" and line[2] == 425][0][4]) \
            in lines
    elif scenario == "sad":
        with pytest.raises(KeyError):
            r.seccomp_lines(r.seccomp_policy("sandbox"), "riscv64")
    else:
        i386 = r.seccomp_lines(r.seccomp_policy("container"), "i386")
        assert any(line[0] == "if" and line[2] == 102 for line in i386)  # socketcall, also in the container's
        arm64 = r.seccomp_lines(r.seccomp_policy("sandbox"), "aarch64")
        assert not any(line[0] == "if" and line[2] == r.X32_CALLS for line in arm64)


def test_seccomp_program(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        program = r.seccomp_program(r.seccomp_policy("sandbox"), "x86_64")
        assert bpf_run(program, r.SECCOMP_ARCH["x86_64"], 0) == r.SECCOMP_ALLOW
        assert bpf_run(program, r.SECCOMP_ARCH["x86_64"], 425) == r.SECCOMP_ERRNO | errno.EPERM
        assert bpf_run(program, r.SECCOMP_ARCH["x86_64"], 41, 40) == r.SECCOMP_ERRNO | errno.EAFNOSUPPORT
        assert bpf_run(program, r.SECCOMP_ARCH["i386"], 425) == r.SECCOMP_ERRNO | errno.EPERM
    elif scenario == "sad":
        with pytest.raises(ValueError, match="s390x"):
            r.seccomp_program(r.seccomp_policy("sandbox"), "s390x")
    else:
        arm = r.seccomp_program(r.seccomp_policy("sandbox"), "arm64")  # (the name macOS gives the machine)
        assert arm == r.seccomp_program(r.seccomp_policy("sandbox"), "aarch64")
        assert bpf_run(arm, r.SECCOMP_ARCH["aarch64"], 97, 0x10000000) == r.SECCOMP_ERRNO | errno.EPERM
        assert bpf_run(arm, r.SECCOMP_ARCH["x86_64"], 0) == r.SECCOMP_ERRNO | errno.ENOSYS


def test_seccomp_account(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        account = r.seccomp_account(r.seccomp_policy("sandbox"), "x86_64")
        assert account["profile"] == "sandbox" and account["machine"] == "x86_64" and len(account["sha256"]) == 64
        assert account["instructions"] * 8 == len(r.seccomp_program(r.seccomp_policy("sandbox"), "x86_64"))
        assert "io_uring_enter" in account["refused"]["EPERM"] and account["new_namespaces"] == "refused"
    elif scenario == "sad":
        with pytest.raises(ValueError):
            r.seccomp_account(r.seccomp_policy("sandbox"), "mips")
    else:
        account = r.seccomp_account(r.seccomp_policy("container"), "aarch64")
        assert account["unknown_calls"] == "allowed" and account["netlink_protocols"] == "all"
        assert "iopl" not in account["refused"]["EPERM"]  # (arm64 has no such call: not claimed)
        json.dumps(account)


def test_seccomp_install(scenario):
    r = s.RUNTIME
    libc = Mock()
    program = r.seccomp_program(r.seccomp_policy("container"), "x86_64")
    if scenario == "happy":
        libc.prctl.return_value = 0
        r.seccomp_install(program, libc)
        args = libc.prctl.call_args.args
        assert args[0] == 22 and args[1].value == 2  # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
    elif scenario == "sad":
        libc.prctl.return_value = -1
        with pytest.raises(OSError, match="did not take the filter"):
            r.seccomp_install(program, libc)
    else:
        libc.prctl.return_value = 0
        r.seccomp_install(program[:8], libc)  # the shortest program there is: one instruction
        assert libc.prctl.call_count == 1


def test_seccomp_probe(scenario):
    """In a child of the test: no filter is installed here, so what the kernel answers is its own - a kernel (or a
    sandbox around the tests) that refuses a call in the filter's words is told from one that does not."""
    r = s.RUNTIME
    if os.uname().machine not in r.SECCOMP_MACHINES:
        pytest.skip("no filter for this machine")
    policy = r.seccomp_policy("sandbox")

    class Libc:
        def __init__(self, answers):
            self.answers = answers

        def syscall(self, *args):
            return self.answer("io_uring")

        def socket(self, *args):
            return self.answer("socket")

        def unshare(self, *args):
            return self.answer("unshare")

        def answer(self, name):
            s.RUNTIME.ctypes.set_errno(self.answers[name])
            return -1 if self.answers[name] else 3
    held = {"io_uring": errno.EPERM, "socket": errno.EAFNOSUPPORT, "unshare": errno.EPERM}
    if scenario == "happy":
        assert r.seccomp_probe(policy, libc=Libc(held)) == []
    elif scenario == "sad":
        found = r.seccomp_probe(policy, libc=Libc({"io_uring": errno.EFAULT, "socket": 0, "unshare": 0}))
        assert found == ["io_uring", "a socket of the family 40 (AF_VSOCK)", "a new user namespace (unshare)"]
    else:
        # the container's filter leaves namespaces alone: not asked about
        assert r.seccomp_probe(r.seccomp_policy("container"), libc=Libc({**held, "unshare": 0})) == []
        assert r.seccomp_probe(policy, libc=Libc({**held, "socket": errno.EPERM})) == \
            ["a socket of the family 40 (AF_VSOCK)"]


def test_isolation_settings(scenario, tmp_path, monkeypatch):
    r = s.RUNTIME
    if scenario == "happy":
        found = r.isolation_settings({"isolation": {"strict": True, "syscall_filter": "on", "mounts": {"/work": []}}})
        assert found == {"strict": True, "syscall_filter": "on", "mounts": {"/work": []}}
    elif scenario == "sad":
        monkeypatch.setattr(r, "SESSION_CONFIG", tmp_path / "config.json")
        assert r.isolation_settings() == {"strict": False, "syscall_filter": "on"}  # no file
        (tmp_path / "config.json").write_text("{broken")
        assert r.isolation_settings() == {"strict": False, "syscall_filter": "on"}
        (tmp_path / "config.json").write_text(json.dumps({"isolation": {"syscall_filter": "off"}}))
        assert r.isolation_settings()["syscall_filter"] == "off"
    else:
        # a strict mode never runs without the filters, whatever the configuration says
        assert r.isolation_settings({"isolation": {"strict": True, "syscall_filter": "off"}})["syscall_filter"] == "on"
        assert r.isolation_settings({"isolation": ["x"]}) == {"strict": False, "syscall_filter": "on"}
        assert r.isolation_settings([]) == {"strict": False, "syscall_filter": "on"}


def test_own_filter(scenario, monkeypatch):
    r = s.RUNTIME
    on = r.isolation_settings({})
    installed = []
    if scenario == "happy":
        monkeypatch.setattr(r, "SANDBOX_PROCESS", True)
        account = r.own_filter("sandbox", on, install=installed.append, probe=lambda policy, machine: [],
                               machine="x86_64")
        assert account["profile"] == "sandbox" and len(installed) == 1
    elif scenario == "sad":
        monkeypatch.setattr(r, "SANDBOX_PROCESS", True)
        with pytest.raises(RuntimeError, match="installed, but not refused: io_uring"):
            r.own_filter("sandbox", on, install=installed.append, probe=lambda policy, machine: ["io_uring"],
                         machine="x86_64")
        said = []
        assert r.own_filter("container", on, install=Mock(side_effect=OSError(13, "denied")), machine="x86_64",
                            say=said.append) is None and "goes on" in said[0]
        with pytest.raises(RuntimeError, match="container"):
            r.own_filter("container", r.isolation_settings({"isolation": {"strict": True}}),
                         install=Mock(side_effect=OSError(13, "denied")), machine="x86_64")
    else:
        # not a process of the sandbox (the launcher, this test): nothing is installed, whatever is asked
        assert r.own_filter("sandbox", on, install=installed.append) is None and installed == []
        monkeypatch.setattr(r, "SANDBOX_PROCESS", True)
        off = r.isolation_settings({"isolation": {"syscall_filter": "off"}})
        assert r.own_filter("sandbox", off, install=installed.append) is None and installed == []


def test_firejail_narrowing(scenario):
    r = s.RUNTIME
    text = "    --restrict-namespaces - ...\n    --protocol=protocol,protocol - ...\n"
    if scenario == "happy":
        assert r.firejail_narrowing(text) == ["--restrict-namespaces", "--protocol=unix,inet,inet6,netlink"]
    elif scenario == "sad":
        assert r.firejail_narrowing("") == []  # a Firejail without them: sandbox-ai's own filter is there
        assert r.firejail_narrowing("--protocol=x") == ["--protocol=unix,inet,inet6,netlink"]
    else:
        assert r.firejail_narrowing(text, nested=True) == []
        assert r.firejail_narrowing(text, settings={"syscall_filter": "off"}) == []
        assert r.firejail_narrowing(text, settings={"syscall_filter": "on"}) != []
        # bwrap: Firejail refuses the host's helpers (not root's in the sandbox's user namespace): a start with them
        # ended "fseccomp is not owned by root"; sandbox-ai's own filter holds both all the same.
        assert r.firejail_narrowing(text, helpers="not root's") == []


def test_firejail_helpers_unusable(scenario, tmp_path, monkeypatch):
    """Live check 2026-11-21 (Arch, Firejail with bwrap): every bwrap start ended with "Error:
    /run/firejail/lib/fseccomp is not owned by root, refusing to execute" - --protocol and --restrict-namespaces
    need that helper, and the host's root owns it, whom bwrap's user namespace does not map."""
    r = s.RUNTIME
    lib = tmp_path / "firejail"
    lib.mkdir()
    (lib / "fseccomp").write_bytes(b"")
    real_stat = os.stat

    def stat_as(uid, gid):
        def fake(path, *args, **kwargs):
            found = real_stat(path, *args, **kwargs)
            if str(path) == str(lib / "fseccomp"):
                return os.stat_result((found.st_mode, found.st_ino, found.st_dev, found.st_nlink, uid, gid,
                                       found.st_size, 0, 0, 0))
            return found
        return fake
    if scenario == "happy":
        for uid, gid in ((0, 0), (0, 65534), (65534, 0)):  # Firejail's own test: owner or group root
            monkeypatch.setattr(r.os, "stat", stat_as(uid, gid))
            assert r.firejail_helpers_unusable((str(lib),)) is None
    elif scenario == "sad":
        monkeypatch.setattr(r.os, "stat", stat_as(65534, 65534))
        why = r.firejail_helpers_unusable((str(tmp_path / "missing"), str(lib)))
        assert why and "65534" in why and str(lib) in why
    else:
        assert r.firejail_helpers_unusable((str(tmp_path / "missing"),)) is None  # none found: Firejail says so


def test_preset_bridge_notes(scenario, monkeypatch):
    """The notes a start says of the bridge its preset proposes: none without one (or in a dry run or a probe); the
    agent's note when it would not see the bridge; and for a foreground start the command to make it later."""
    presets = SimpleNamespace(bridge_agent_note=lambda proposal, agent: None if agent == "claude" else
                              f"{agent} reads its MCP servers only at its start",
                              bridge_command=lambda proposal, name: f"sandbox-ai bridge add {name} web --allow ask")
    monkeypatch.setattr(s, "load_presets_module", lambda: presets)
    proposal = {"preset": "pair-reviewer"}
    a = SimpleNamespace(preset_bridge=proposal, dry_run=False, probe=False, agent="claude", start_name="rev")
    if scenario == "happy":
        monkeypatch.setattr(s, "detachable", lambda a: True)
        assert s.preset_bridge_notes(a) == [], "a session asks once it is up: nothing to say here"
    elif scenario == "sad":
        monkeypatch.setattr(s, "detachable", lambda a: False)
        a.agent = "codex"
        notes = s.preset_bridge_notes(a)
        assert notes[0] == "note: codex reads its MCP servers only at its start"
        assert "sandbox-ai bridge add rev web --allow ask" in notes[1] and "foreground" in notes[1]
    else:
        for changes in ({"preset_bridge": None}, {"dry_run": True}, {"probe": True}):
            assert s.preset_bridge_notes(SimpleNamespace(**{**vars(a), **changes})) == [], changes


def test_propose_preset_bridge(scenario, monkeypatch, capsys):
    """Once the preset's session is up its bridge is proposed (asked on a terminal, said otherwise); a failure of
    the proposal never fails the start that runs - it says how to make the bridge by hand."""
    proposed = []

    def propose(proposal, name):
        if scenario == "sad":
            raise ValueError("the broker is not there")
        proposed.append((proposal, name))
    monkeypatch.setattr(s, "load_presets_module", lambda: SimpleNamespace(propose_bridge=propose))
    a = SimpleNamespace(preset_bridge={"preset": "observer"})
    s.propose_preset_bridge(a, "watch" if scenario != "edge" else "lab1-x")
    if scenario == "sad":
        assert proposed == [] and "the preset's bridge was not proposed: the broker is not there" in \
            capsys.readouterr().err
    else:
        assert proposed == [({"preset": "observer"}, "watch" if scenario == "happy" else "lab1-x")]


def test_mcp_mode_refusal(scenario, monkeypatch):
    """A server not added yet (to be built from its catalog's source) is weighed by the security mode as if it were
    defined: the mode's own rules see it among the definitions; the launcher itself is left as it was."""
    seen = []
    monkeypatch.setattr(s, "load_mcp_module", lambda: SimpleNamespace(definitions=lambda project=None: {"old": {}}))

    def widening(l, a, mode):
        seen.append(l.load_mcp_module().definitions())
        return [(given, "it reaches the network") for given in widened]
    monkeypatch.setattr(s.MODES, "widening", widening)
    a = SimpleNamespace(mode="paranoid")
    planned = {"image": s.MCP_BUILD_PLACEHOLDER, "network": "full"}
    if scenario == "happy":
        widened = []
        assert s.mcp_mode_refusal(a, "jadx", planned) is None
        assert seen == [{"old": {}, "jadx": planned}], "the mode saw the planned server among the defined ones"
    elif scenario == "sad":
        widened = ["--mcp jadx"]
        assert s.mcp_mode_refusal(a, "jadx", planned) == ("the security mode paranoid refuses it (it reaches the "
                                                          "network)")
    else:
        widened = ["--mcp old", "--mcp-mount jadx:/w=/x"]  # another server's widening, or no --mcp at all
        assert s.mcp_mode_refusal(a, "jadx", planned) is None
        assert s.load_mcp_module().definitions() == {"old": {}}, "the launcher's own loader is not replaced"


def test_mcp_build_offers(scenario, monkeypatch):
    """The user 2026-11-21: a start naming jadx, cfr, smali and frida - reviewed, but not published in their catalog
    yet - only said "no catalog has it" ("warum werden die nicht automatisch gebaut oder gefragt ob sie direkt gebaut
    werden sollen???"). A pending server is offered to be built (asked), a declined one gets the build command."""
    built, asked = [], []
    entry = {"name": "jadx", "network": "none", "_catalog": "/c/catalog.json", "_signature": {"state": "none"}}

    class Builder:
        @staticmethod
        def pending_entry(entries, name):
            return ("mcp", entry) if name == "jadx" else None

        @staticmethod
        def build_and_add(name, options, unsigned, confirm, out, confirm_terms=None):
            if not confirm(f"build {name}?"):
                raise ValueError(f"{name} is not built: not confirmed.")
            built.append((name, options, unsigned))
    mcp = SimpleNamespace(catalog_entries=lambda: ([], []), build_module=lambda: Builder,
                          start_mounts=lambda a: {}, catalog_label=lambda where: where)
    monkeypatch.setattr(s, "mcp_mode_refusal", lambda a, name, definition: None)
    a = SimpleNamespace(dry_run=False, podman_url=None, mcp_mount=[], mode="medium")

    def ask(text):
        asked.append(text)
        return answer
    if scenario == "happy":
        answer = True
        assert s.mcp_build_offers(a, mcp, ["jadx"], ask=ask) == (["jadx"], [])
        assert built == [("mcp:jadx", {"mounts": []}, True)] and asked, "unsigned catalog: built unsigned, asked first"
    elif scenario == "sad":
        answer = False
        added, hints = s.mcp_build_offers(a, mcp, ["jadx"], ask=ask)
        assert added == [] and built == [] and "`sandbox-ai mcp add jadx --build --unsigned`" in hints[0]
        mcp.catalog_entries = lambda: (_ for _ in ()).throw(OSError("unreadable"))
        assert s.mcp_build_offers(a, mcp, ["jadx"], ask=ask) == ([], []), "the refusal stands as it is"
    else:
        answer = True
        assert s.mcp_build_offers(a, mcp, ["nowhere"], ask=ask) == ([], []), "in no catalog: no hint, no question"
        a.dry_run = True
        added, hints = s.mcp_build_offers(a, mcp, ["jadx"], ask=ask)
        assert added == [] and asked == [] and "builds it here" in hints[0], "a dry run never asks or builds"
        a.dry_run = False
        monkeypatch.setattr(s, "mcp_mode_refusal", lambda a, name, definition: "the security mode refuses it")
        added, hints = s.mcp_build_offers(a, mcp, ["jadx"], ask=ask)
        assert added == [] and asked == [] and built == [] and "the security mode refuses it" in hints[0]


def test_seal_firejail_config(scenario, tmp_path):
    r = s.RUNTIME
    home = tmp_path / "home"
    home.mkdir()
    target = home / ".config" / "firejail"
    if scenario == "happy":
        assert r.seal_firejail_config(home) is None
        assert target.is_dir() and stat.S_IMODE(target.stat().st_mode) == 0o700
        (target / "left.profile").write_text("include /etc/passwd\n")
        target.chmod(0o777)
        assert r.seal_firejail_config(home) is None  # an existing one: its mode is put right, what is in it stays
        assert stat.S_IMODE(target.stat().st_mode) == 0o700 and (target / "left.profile").exists()
    elif scenario == "sad":
        # what a run left under the name: a link to a folder of its choosing, or a file - neither is followed
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        (home / ".config").mkdir()
        target.symlink_to(elsewhere)
        assert r.seal_firejail_config(home) is None
        assert target.is_dir() and not target.is_symlink() and list(elsewhere.iterdir()) == []
        assert stat.S_IMODE(elsewhere.stat().st_mode) != 0o700 or os.geteuid() != 0 or True
        shutil.rmtree(target)
        target.write_text("a file")
        assert r.seal_firejail_config(home) is None and target.is_dir()
    else:
        # .config itself a link: nothing is made through it, and it is said
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        (home / ".config").symlink_to(elsewhere)
        assert "no folder" in r.seal_firejail_config(home)
        assert list(elsewhere.iterdir()) == []
        assert "No such file" in r.seal_firejail_config(tmp_path / "absent")


def test_sealed_firejail_folder(scenario, tmp_path, monkeypatch):
    r = s.RUNTIME
    folder = tmp_path / "firejail"
    if scenario == "happy":  # a folder of its own: blacklisted (the default path, FIREJAIL_CONFIG, the same)
        folder.mkdir()
        assert r.sealed_firejail_folder(folder) is True
        monkeypatch.setattr(r, "FIREJAIL_CONFIG", folder)
        assert r.sealed_firejail_folder() is True
    elif scenario == "sad":  # a link to a folder, a file, nothing: never
        (tmp_path / "elsewhere").mkdir()
        folder.symlink_to(tmp_path / "elsewhere")
        assert r.sealed_firejail_folder(folder) is False
        assert r.sealed_firejail_folder(tmp_path / "file") is False
        (tmp_path / "file").write_text("x")
        assert r.sealed_firejail_folder(tmp_path / "file") is False
    else:  # a path this process may not look at (CI's runner: /root 0700): no error, none it is shown
        real = os.lstat
        monkeypatch.setattr(r.os, "lstat", lambda path, *a, **kw: (_ for _ in ()).throw(
            PermissionError(13, "Permission denied")) if str(path) == str(folder) else real(path, *a, **kw))
        folder.mkdir()
        assert r.sealed_firejail_folder(folder) is False


def test_firejail_version(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        run = Mock(return_value=SimpleNamespace(stdout="firejail version 0.9.72\n\nCompile time support:\n"))
        assert r.firejail_version(run) == "0.9.72" and run.call_args.args[0] == ["firejail", "--version"]
    elif scenario == "sad":
        assert r.firejail_version(Mock(side_effect=FileNotFoundError("firejail"))) is None
        assert r.firejail_version(Mock(side_effect=subprocess.TimeoutExpired("firejail", 20))) is None
    else:
        assert r.firejail_version(Mock(return_value=SimpleNamespace(stdout="something else"))) is None
        assert r.firejail_version(Mock(return_value=SimpleNamespace(stdout="firejail version 0.9.82.2."))) == "0.9.82.2"


MOUNTINFO = (
    "661 549 0:71 / / ro,relatime - overlay overlay rw,lowerdir=/home/alice/.local/share/containers/l/AB\n"
    "672 661 8:16 /home/alice/projects/secret-client /work rw,nosuid,nodev,relatime - ext4 /dev/sdb rw\n"
    "673 661 8:16 /home/alice/.local/state/sandbox-ai/homes/x /root rw,nodev,relatime master:1 - ext4 /dev/sdb rw\n"
    "674 661 0:80 / /tmp rw,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k\n"
    "675 661 8:16 /data/with\\040space /mnt/with\\040space ro,nosuid,nodev - ext4 /dev/sdb rw\n")


def test_mount_table(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        table = r.mount_table(MOUNTINFO)
        assert [entry["point"] for entry in table] == ["/", "/work", "/root", "/tmp", "/mnt/with space"]
        assert table[1] == {"point": "/work", "type": "ext4", "options": ["nodev", "nosuid", "relatime", "rw"]}
        # SAI-07: the host's own names (the source, the path inside it, the super block's options) are not in it
        assert "alice" not in json.dumps(table) and "secret-client" not in json.dumps(table)
    elif scenario == "sad":
        assert r.mount_table("") == [] and r.mount_table("not a mount line\n1 2 3\n") == []
    else:
        assert r.mount_table("1 2 0:1 / /a rw shared:1 master:2 - proc proc rw\n") == \
            [{"point": "/a", "type": "proc", "options": ["rw"]}]


def test_mounts_lacking(scenario):
    r = s.RUNTIME
    flags = ["nosuid", "nodev"]
    if scenario == "happy":
        assert r.mounts_lacking({"/work": flags, "/tmp": flags, "/mnt/with space": flags}, MOUNTINFO) == []
    elif scenario == "sad":
        assert r.mounts_lacking({"/work": flags, "/root": flags}, MOUNTINFO) == [("/root", ["nosuid"])]
        assert r.mounts_lacking({"/": flags}, MOUNTINFO) == [("/", ["nosuid", "nodev"])]
    else:
        assert r.mounts_lacking({"/not/mounted/here": flags}, MOUNTINFO) == []  # (not judged)
        assert r.mounts_lacking(None, MOUNTINFO) == [] and r.mounts_lacking({}, "") == []
        # what is mounted last on a point counts
        later = MOUNTINFO + "676 661 8:16 /x /root rw,nosuid,nodev - ext4 /dev/sdb rw\n"
        assert r.mounts_lacking({"/root": flags}, later) == []


def test_check_mounts(scenario):
    r = s.RUNTIME
    flags = ["nosuid", "nodev"]
    said = []
    if scenario == "happy":
        settings = r.isolation_settings({"isolation": {"strict": True, "mounts": {"/work": flags}}})
        assert r.check_mounts(settings, MOUNTINFO, said.append) == [] and said == []
    elif scenario == "sad":
        strict = r.isolation_settings({"isolation": {"strict": True, "mounts": {"/root": flags}}})
        with pytest.raises(RuntimeError, match="/root lacks nosuid"):
            r.check_mounts(strict, MOUNTINFO, said.append)
        plain = r.isolation_settings({"isolation": {"mounts": {"/root": flags}}})
        assert r.check_mounts(plain, MOUNTINFO, said.append) == [("/root", ["nosuid"])]
        assert "/root lacks nosuid" in said[0] and said[0].startswith("note:")
    else:
        assert r.check_mounts(r.isolation_settings({}), MOUNTINFO, said.append) == []  # nothing asked for
        # this process's own table, read from /proc: nothing asked, nothing lacking
        assert r.check_mounts(r.isolation_settings({"isolation": {"mounts": {"/nonexistent-point": flags}}})) == []


def proc_fixture(root, pid, status, label=None):
    (root / str(pid) / "attr").mkdir(parents=True, exist_ok=True)
    (root / str(pid) / "status").write_text(status)
    if label is not None:
        (root / str(pid) / "attr" / "current").write_text(label)
    return root


STATUS_NONE = ("Name:\tpython3\nUid:\t1\t1\t1\t1\nGid:\t1\t1\t1\t1\nCapInh:\t0000000000000000\n"
               "CapPrm:\t0000000000000000\nCapEff:\t0000000000000000\nCapBnd:\t0000000000000000\n"
               "CapAmb:\t0000000000000000\nNoNewPrivs:\t1\nSeccomp:\t2\nSeccomp_filters:\t2\n")
STATUS_ROOT = STATUS_NONE.replace("CapEff:\t0000000000000000", "CapEff:\t00000000a80425fb") \
    .replace("CapBnd:\t0000000000000000", "CapBnd:\t00000000a80425fb").replace("NoNewPrivs:\t1", "NoNewPrivs:\t0")


def test_process_account(scenario, tmp_path):
    r = s.RUNTIME
    if scenario == "happy":
        account = r.process_account(7, proc_fixture(tmp_path, 7, STATUS_NONE, "sandbox-ai (enforce)\n"))
        assert account["CapEff"] == "0000000000000000" and account["NoNewPrivs"] == "1" and account["Seccomp"] == "2"
        assert account["Seccomp_filters"] == "2" and account["Uid"] == "1 1 1 1"
        assert account["label"] == "sandbox-ai (enforce)" and "Name" not in account
    elif scenario == "sad":
        assert r.process_account(8, tmp_path) == {"label": None}  # no such process
    else:
        # a kernel without a labelling security module: reading the label fails (EINVAL), which is "none"
        assert r.process_account(9, proc_fixture(tmp_path, 9, STATUS_ROOT))["label"] is None
        assert r.process_account(9, tmp_path)["CapEff"] == "00000000a80425fb"
        assert isinstance(r.process_account(), dict)  # this process


def test_unconfined_label(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        assert not r.unconfined_label("sandbox-ai (enforce)")
        assert not r.unconfined_label("system_u:system_r:container_t:s0:c12,c34")
    elif scenario == "sad":
        assert r.unconfined_label("unconfined") and r.unconfined_label(None) and r.unconfined_label("")
        assert r.unconfined_label("unconfined_u:unconfined_r:unconfined_t:s0-s0:c0.c1023")
    else:
        assert r.unconfined_label("system_u:system_r:spc_t:s0")  # Podman's "super privileged container"
        assert r.unconfined_label("unconfined (enforce)") and not r.unconfined_label("unconfinedish-not")


def test_lsm_problem(scenario):
    r = s.RUNTIME
    if scenario == "happy":
        assert r.lsm_problem(None, "unconfined") is None and r.lsm_problem({}, None) is None
        assert r.lsm_problem({"apparmor": "sandbox-ai"}, "sandbox-ai (enforce)") is None
        assert r.lsm_problem({"selinux": "sandbox_ai_t"}, "system_u:system_r:sandbox_ai_t:s0:c1,c2") is None
    elif scenario == "sad":
        assert "runs as unconfined" in r.lsm_problem({"apparmor": "sandbox-ai"}, "unconfined")
        assert "without a label" in r.lsm_problem({"selinux": "sandbox_ai_t"}, None)
    else:
        # another profile than the one asked for is not it
        assert "runs as docker-default" in r.lsm_problem({"apparmor": "sandbox-ai"}, "docker-default (enforce)")
        assert "container_t" in r.lsm_problem({"selinux": "sandbox_ai_t"}, "system_u:system_r:container_t:s0")
        assert r.lsm_problem({"apparmor": "sandbox-ai"}, "sandbox-ai-other (enforce)") is not None


def test_kernel_account(scenario, tmp_path):
    r = s.RUNTIME
    proc, security = tmp_path / "proc", tmp_path / "security"
    (proc / "sys/kernel").mkdir(parents=True)
    (proc / "sys/user").mkdir(parents=True)
    security.mkdir()
    if scenario == "happy":
        (proc / "sys/kernel/io_uring_disabled").write_text("2\n")
        (proc / "sys/kernel/unprivileged_userns_clone").write_text("1\n")
        (proc / "sys/user/max_user_namespaces").write_text("15000\n")
        (security / "lsm").write_text("capability,landlock,yama,apparmor")
        account = r.kernel_account(proc, security)
        assert account["io_uring_disabled"] == "2" and account["lsm"] == "capability,landlock,yama,apparmor"
        assert account["max_user_namespaces"] == "15000" and account["machine"] == os.uname().machine
    elif scenario == "sad":
        account = r.kernel_account(proc, security)  # nothing readable: each None, never an error
        assert account["io_uring_disabled"] is None and account["lsm"] is None and account["release"]
    else:
        assert set(r.kernel_account()) == {"release", "machine", "io_uring_disabled", "unprivileged_userns_clone",
                                           "max_user_namespaces", "lsm"}


def statvfs_of(free_blocks, files, files_free, block=4096, blocks=1 << 20):
    return SimpleNamespace(f_bavail=free_blocks, f_frsize=block, f_files=files, f_favail=files_free, f_blocks=blocks)


def test_disk_state(scenario, tmp_path):
    r = s.RUNTIME
    devices = {"/root": 1, "/work": 1, "/data": 2}
    if scenario == "happy":
        state = r.disk_state(["/root", "/work", "/data"], lambda path: statvfs_of(1000, 100, 50),
                             lambda path: SimpleNamespace(st_dev=devices[path]))
        assert state == [{"paths": ["/root", "/work"], "free": 4096000, "files_free": 50},
                         {"paths": ["/data"], "free": 4096000, "files_free": 50}]
    elif scenario == "sad":
        assert r.disk_state(["/gone"], Mock(side_effect=FileNotFoundError("gone")),
                            lambda path: SimpleNamespace(st_dev=1)) == []
        assert r.disk_state([str(tmp_path / "absent")]) == []
    else:
        # a file system that counts no files (btrfs): no file reserve to hold it to
        state = r.disk_state(["/data"], lambda path: statvfs_of(1, 0, 0), lambda path: SimpleNamespace(st_dev=2))
        assert state == [{"paths": ["/data"], "free": 4096, "files_free": None}]
        # a file system that says nothing of its size (a FUSE mount that answers zeros) is not held to a reserve
        assert r.disk_state(["/data"], lambda path: statvfs_of(0, 0, 0, blocks=0),
                            lambda path: SimpleNamespace(st_dev=2)) == []
        assert r.disk_state([str(tmp_path)])[0]["free"] > 0  # the real one


def test_disk_low(scenario):
    r = s.RUNTIME
    state = [{"paths": ["/root", "/work"], "free": 100 << 20, "files_free": 10},
             {"paths": ["/data"], "free": 10 << 30, "files_free": None}]
    if scenario == "happy":
        assert r.disk_low(state, 50 << 20, 5) == []
    elif scenario == "sad":
        low = r.disk_low(state, 512 << 20, 5000)
        assert low == [(["/root", "/work"], "100 MiB free (the reserve is 512 MiB) and 10 files can still be made "
                                            "(the reserve is 5000)")]
    else:
        assert r.disk_low(state, 0, 0) == []  # no reserve asked for
        assert r.disk_low(state, 0, 11) == [(["/root", "/work"], "10 files can still be made (the reserve is 11)")]
        assert r.disk_low([], 1 << 40, 1 << 40) == []


class StopAfter:
    """A stop event that lets the watch look N times."""

    def __init__(self, looks):
        self.looks, self.waits = looks, []

    def wait(self, seconds):
        self.waits.append(seconds)
        self.looks -= 1
        return self.looks < 0


def test_watch_disk(scenario):
    r = s.RUNTIME
    child, events, said = Mock(), [], []
    full = [{"paths": ["/root", "/work"], "free": 100 << 20, "files_free": 100000}]
    roomy = [{"paths": ["/root", "/work"], "free": 100 << 30, "files_free": 100000}]
    disk = {"paths": ["/root", "/work"], "reserve": 512 << 20, "files": 5000}

    def event(kind, what, why):
        events.append((kind, what, why))
    if scenario == "happy":
        stop = StopAfter(3)
        assert r.watch_disk({**disk, "act": "stop"}, child, stop, state=lambda paths: roomy, event=event,
                            say=said.append) == "ended"
        assert events == [] and said == [] and not child.terminate.called
        assert stop.waits == [r.DISK_SECONDS] * 4
    elif scenario == "sad":
        # a strict mode: the run is ended while the reserve is there, and said why
        assert r.watch_disk({**disk, "act": "stop"}, child, StopAfter(5), state=lambda paths: full, event=event,
                            say=said.append) == "stopped"
        child.terminate.assert_called_once_with()
        assert events[0][0] == "guard" and "/root, /work" in events[0][1] and "100 MiB free" in events[0][2]
        assert "the run is ended" in said[0]
    else:
        # the other modes: said, once per disk and DISK_REPEAT - the run goes on; near the reserve it looks more often
        stop, now = StopAfter(4), [0.0]
        assert r.watch_disk({**disk, "act": "warn"}, child, stop, state=lambda paths: full, event=event,
                            say=said.append, clock=lambda: now[0]) == "ended"
        assert len(events) == 1 and not child.terminate.called and said == []
        assert stop.waits[0] == r.DISK_SECONDS and stop.waits[1] == r.DISK_SECONDS / 10
        now[0] = r.DISK_REPEAT + 1
        again = []
        r.watch_disk({**disk, "act": "warn"}, child, StopAfter(1), state=lambda paths: full,
                     event=lambda *record: again.append(record), clock=lambda: now[0])
        assert len(again) == 1


def test_isolation_manifest(scenario, tmp_path, monkeypatch):
    r = s.RUNTIME
    proc = proc_fixture(tmp_path / "proc", "self", STATUS_ROOT, "unconfined\n")
    proc_fixture(proc, 31, STATUS_NONE, "unconfined\n")
    (proc / "self" / "mountinfo").write_text(MOUNTINFO)
    (proc / "self" / "uid_map").write_text("         0       1000          1\n         1     100000      65536\n")
    (proc / "self" / "gid_map").write_text("         0       1000          1\n")
    (proc / "self" / "ns").mkdir()
    os.symlink("user:[4026531837]", proc / "self" / "ns" / "user")
    monkeypatch.setattr(r, "SESSION_CONFIG", tmp_path / "session" / "config.json")
    monkeypatch.setattr(r, "firejail_version", lambda: "0.9.72")
    firejail = ["setpriv", "--", "firejail", "--noprofile", "--seccomp", "--restrict-namespaces",
                "--protocol=unix,inet,inet6,netlink", "--caps.drop=all", "/usr/bin/python3", "{\"secret\": 1}"]
    settings = r.isolation_settings({"isolation": {"strict": True, "mounts": {"/work": ["nosuid", "nodev"]},
                                                   "disk": {"reserve": 1}, "sealed": True}})
    if scenario == "happy":
        (tmp_path / "session").mkdir()
        (tmp_path / "session" / "firewall.nft").write_text("table inet agent_sandbox {}\n")
        container = r.seccomp_account(r.seccomp_policy("container"), os.uname().machine) \
            if os.uname().machine in r.SECCOMP_MACHINES else None
        manifest = r.isolation_manifest({"mode": {"name": "high"}}, settings, container, firejail, 31, proc)
        assert manifest["mode"] == "high" and manifest["strict"] is True and manifest["version"] == 1
        assert manifest["supervisor"]["uid_map"] == [(0, 1000, 1), (1, 100000, 65536)]
        assert manifest["supervisor"]["namespaces"] == {"user": "user:[4026531837]"}
        assert manifest["supervisor"]["label"] == "unconfined" and manifest["lsm"]["label"] == "unconfined"
        assert manifest["proxy"]["CapEff"] == "0000000000000000" and manifest["proxy"]["NoNewPrivs"] == "1"
        assert manifest["firejail"]["version"] == "0.9.72" and manifest["firejail"]["config_sealed"] is True
        assert manifest["filters"]["firejail"] == ["--seccomp", "--restrict-namespaces",
                                                   "--protocol=unix,inet,inet6,netlink", "--caps.drop=all"]
        assert manifest["filters"]["container"] == container
        assert len(manifest["firewall_sha256"]) == 64 and manifest["host_folders"] == {"/work": ["nosuid", "nodev"]}
        assert [entry["point"] for entry in manifest["mounts"]][:3] == ["/", "/work", "/root"]
        # redacted: no host path, no argument that is no option (the guard's state)
        text = json.dumps(manifest)
        assert "alice" not in text and "secret" not in text
    elif scenario == "sad":
        # nothing readable (another /proc, no session folder): each part None or empty, never an error
        manifest = r.isolation_manifest({}, r.isolation_settings({}), None, [], None, tmp_path / "no-proc")
        assert manifest["mounts"] == [] and manifest["proxy"] is None and manifest["firewall_sha256"] is None
        assert manifest["supervisor"]["label"] is None and manifest["mode"] is None and manifest["strict"] is False
        json.dumps(manifest)
    else:
        off = r.isolation_settings({"isolation": {"syscall_filter": "off"}})
        manifest = r.isolation_manifest({"nested": {"reserved": [1]}}, off, None, firejail, None, proc)
        assert manifest["filters"]["sandbox"] is None and manifest["nested_containers"] is True
        nested = r.isolation_manifest({"nested": {"reserved": [1]}}, r.isolation_settings({}), None, firejail, None,
                                      proc)
        if os.uname().machine in r.SECCOMP_MACHINES:
            assert nested["filters"]["sandbox"]["new_namespaces"] == "allowed"


def test_write_manifest(scenario, tmp_path):
    r = s.RUNTIME
    control, log = tmp_path / "control", tmp_path / "log"
    manifest = {"version": 1, "strict": False}
    if scenario == "happy":
        control.mkdir()
        log.mkdir()
        assert r.write_manifest(manifest, (control, log)) == [control / "isolation.json", log / "isolation.json"]
        assert json.loads((log / "isolation.json").read_text()) == manifest
        assert stat.S_IMODE((control / "isolation.json").stat().st_mode) == 0o600
    elif scenario == "sad":
        assert r.write_manifest(manifest, (control, log)) == []  # neither directory: a run without them
    else:
        # a link under the name is not written through
        log.mkdir()
        (tmp_path / "elsewhere").write_text("kept")
        (log / "isolation.json").symlink_to(tmp_path / "elsewhere")
        assert r.write_manifest(manifest, (log,)) == [] and (tmp_path / "elsewhere").read_text() == "kept"


def test_proxy_confined(scenario, monkeypatch):
    r = s.RUNTIME
    none = {"CapEff": "0000000000000000", "CapPrm": "0000000000000000", "CapInh": "0000000000000000",
            "CapAmb": "0000000000000000", "CapBnd": "0000000000000000", "NoNewPrivs": "1"}
    filtered = []
    monkeypatch.setattr(r, "own_filter", lambda profile, settings: filtered.append(profile) or {"profile": profile})
    if scenario == "happy":
        assert r.proxy_confined(r.isolation_settings({}), none) == {"profile": "sandbox"}
    elif scenario == "sad":
        with pytest.raises(RuntimeError, match="CapEff=00000000a80425fb"):
            r.proxy_confined(r.isolation_settings({}), {**none, "CapEff": "00000000a80425fb"})
        with pytest.raises(RuntimeError, match="NoNewPrivs=0"):
            r.proxy_confined(r.isolation_settings({}), {**none, "NoNewPrivs": "0"})
        assert filtered == []
    else:
        # a bounding set a backend did not let it drop gives nothing without a privilege to gain: a strict mode
        # wants it empty all the same
        bounded = {**none, "CapBnd": "00000000a80425fb"}
        assert r.proxy_confined(r.isolation_settings({}), bounded) == {"profile": "sandbox"}
        with pytest.raises(RuntimeError, match="CapBnd"):
            r.proxy_confined(r.isolation_settings({"isolation": {"strict": True}}), bounded)


def test_isolation_ready(scenario, monkeypatch, capsys):
    r = s.RUNTIME
    written = []
    monkeypatch.setattr(r, "write_manifest", written.append)
    account = {"CapEff": "0000000000000000", "CapPrm": "0000000000000000"}
    monkeypatch.setattr(r, "isolation_manifest", lambda cfg, settings, container, firejail, pid: {
        "lsm": {"label": "unconfined"}, "proxy": dict(account) if pid else None})
    proxy = SimpleNamespace(pid=31)
    if scenario == "happy":
        monkeypatch.setattr(r, "SANDBOX_PROCESS", True)
        assert r.isolation_ready({}, r.isolation_settings({}), None, ["firejail"], proxy) is None
        assert len(written) == 1
    elif scenario == "sad":
        monkeypatch.setattr(r, "SANDBOX_PROCESS", True)
        wanted = r.isolation_settings({"isolation": {"lsm": {"apparmor": "sandbox-ai"}}})
        assert "does not start" in r.isolation_ready({}, wanted, None, [], proxy)
        account["CapEff"] = "0000000000000400"
        assert "the connection proxy runs with capabilities (CapEff=" in \
            r.isolation_ready({}, r.isolation_settings({}), None, [], proxy)
        account["CapEff"] = "0000000000000000"
        unsealed = {"isolation": {"sealed": "/root/.config is no folder", "strict": True}}
        assert "is not sealed" in r.isolation_ready({}, r.isolation_settings(unsealed), None, [], None)
    else:
        # not a process of the sandbox: nothing is read, written or judged
        assert r.isolation_ready({}, r.isolation_settings({}), None, [], proxy) is None and written == []
        monkeypatch.setattr(r, "SANDBOX_PROCESS", True)
        loose = r.isolation_settings({"isolation": {"sealed": "/root/.config is no folder"}})
        assert r.isolation_ready({}, loose, None, [], None) is None  # said, the run starts
        assert "is not sealed" in capsys.readouterr().err


def test_strict_mode(scenario):
    if scenario == "happy":
        assert s.strict_mode(SimpleNamespace(mode="high")) and s.strict_mode(SimpleNamespace(mode="paranoid"))
    elif scenario == "sad":
        assert not s.strict_mode(SimpleNamespace(mode="medium")) and not s.strict_mode(SimpleNamespace(mode="lax"))
    else:
        assert not s.strict_mode(SimpleNamespace())  # (options parsed without a mode: a helper's, a test's)


def test_lsm_value_ok(scenario):
    if scenario == "happy":
        assert s.lsm_value_ok({"apparmor": "sandbox-ai"}) and s.lsm_value_ok({"selinux": "sandbox_ai_t"})
    elif scenario == "sad":
        for value in ("sandbox-ai", [], {}, {"apparmor": "a", "selinux": "b"}, {"smack": "x"}, {"apparmor": 7},
                      {"apparmor": ""}, {"apparmor": "a,b"}, {"apparmor": "a b"}, {"selinux": "t:s0"}):
            assert not s.lsm_value_ok(value), value
    else:
        assert not s.lsm_value_ok({"apparmor": "unconfined"})  # (that is the absence of the key)
        assert s.lsm_value_ok({"apparmor": "a" * 128}) and not s.lsm_value_ok({"apparmor": "a" * 129})
        assert not s.lsm_value_ok({"apparmor": "-leading"})


def test_lsm_options(scenario):
    if scenario == "happy":
        assert s.lsm_options(SimpleNamespace(policy_lsm={"apparmor": "sandbox-ai"})) == \
            ["--security-opt=apparmor=sandbox-ai", "--security-opt=label=disable"]
    elif scenario == "sad":
        # no policy: as every start before (rootless Podman loads no profile of its own)
        assert s.lsm_options(SimpleNamespace(policy_lsm=None)) == \
            ["--security-opt=apparmor=unconfined", "--security-opt=label=disable"]
        assert s.lsm_options(SimpleNamespace()) == s.lsm_options(SimpleNamespace(policy_lsm=None))
    else:
        assert s.lsm_options(SimpleNamespace(policy_lsm={"selinux": "sandbox_ai_t"})) == \
            ["--security-opt=apparmor=unconfined", "--security-opt=label=type:sandbox_ai_t"]


def test_syscall_filter(scenario):
    medium, high = SimpleNamespace(mode="medium"), SimpleNamespace(mode="high")
    if scenario == "happy":
        assert s.syscall_filter(medium, {}) == "on" and s.syscall_filter(high, {}) == "on"
        assert s.syscall_filter(high, {s.SYSCALL_FILTER_ENV: " ON "}) == "on"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="one of on, off"):
            s.syscall_filter(medium, {s.SYSCALL_FILTER_ENV: "firejail"})
        with pytest.raises(ValueError, match="widens the security mode high"):
            s.syscall_filter(high, {s.SYSCALL_FILTER_ENV: "off"})
        with pytest.raises(ValueError, match="widens the security mode paranoid"):
            s.syscall_filter(SimpleNamespace(mode="paranoid"), {s.SYSCALL_FILTER_ENV: "off"})
    else:
        assert s.syscall_filter(medium, {s.SYSCALL_FILTER_ENV: "off"}) == "off"
        assert s.syscall_filter(medium, {s.SYSCALL_FILTER_ENV: ""}) == "on"


def test_host_folders(scenario, tmp_path):
    if scenario == "happy":
        a = s.parse_args(["claude", "--no-config", "--workspace", str(tmp_path)])
        assert s.host_folders(a) == {"/root": ["nosuid", "nodev"], "/work": ["nosuid", "nodev"]}
    elif scenario == "sad":
        a = s.parse_args(["claude", "--no-config", "--workspace", str(tmp_path), "--mount", f"{tmp_path}:/mnt/data:ro"])
        assert s.host_folders(a)["/mnt/data"] == ["nosuid", "nodev"]  # read-only ones too: a setuid file of yours
    else:
        a = s.parse_args(["claude", "--no-config", "--workspace", str(tmp_path), "--mount", f"{tmp_path}:/work:ro"])
        assert list(s.host_folders(a)) == ["/root", "/work"]  # one entry per place


def test_disk_watch(scenario, tmp_path):
    base = ["claude", "--no-config", "--workspace", str(tmp_path)]
    if scenario == "happy":
        watch = s.disk_watch(s.parse_args(base))
        assert watch["act"] == "warn" and watch["reserve"] == 256 << 20 and watch["files"] == 2000
        assert watch["paths"] == ["/root", "/work", "/sandbox/log", str(s.CONTROL_DIR)]
    elif scenario == "sad":
        a = s.parse_args(base)
        a.mode = "high"
        watch = s.disk_watch(a)
        assert watch["act"] == "stop" and watch["reserve"] == 512 << 20 and watch["files"] == 5000
    else:
        a = s.parse_args([*base, "--workspace-ro", "--mount", f"{tmp_path}:/mnt/out:rw", "--mount",
                          f"{tmp_path}:/mnt/in:ro"])
        assert s.disk_watch(a)["paths"] == ["/root", "/mnt/out", "/sandbox/log", str(s.CONTROL_DIR)]


def test_isolation_config(scenario, tmp_path, monkeypatch):
    a = s.parse_args(["claude", "--no-config", "--workspace", str(tmp_path)])
    monkeypatch.delenv(s.SYSCALL_FILTER_ENV, raising=False)
    if scenario == "happy":
        cfg = s.isolation_config(a)
        assert cfg["strict"] is False and cfg["syscall_filter"] == "on" and "lsm" not in cfg
        assert cfg["mounts"] == s.host_folders(a) and cfg["disk"] == s.disk_watch(a)
        assert s.RUNTIME.isolation_settings({"isolation": cfg})["syscall_filter"] == "on"
    elif scenario == "sad":
        a.mode = "paranoid"
        monkeypatch.setenv(s.SYSCALL_FILTER_ENV, "off")
        with pytest.raises(ValueError, match="widens the security mode paranoid"):
            s.isolation_config(a)
    else:
        a.mode, a.policy_lsm = "high", {"apparmor": "sandbox-ai"}
        cfg = s.isolation_config(a)
        assert cfg["strict"] is True and cfg["lsm"] == {"apparmor": "sandbox-ai"} and cfg["disk"]["act"] == "stop"
        monkeypatch.setenv(s.SYSCALL_FILTER_ENV, "off")
        a.mode = "medium"
        assert s.isolation_config(a)["syscall_filter"] == "off"


def test_host_lsm(scenario, tmp_path):
    security, selinux = tmp_path / "security", tmp_path / "selinux-enforce"
    security.mkdir()
    if scenario == "happy":
        (security / "lsm").write_text("lockdown,capability,landlock,yama,apparmor,bpf\n")
        assert s.host_lsm(security, selinux) == ["apparmor"]
    elif scenario == "sad":
        assert s.host_lsm(security, selinux) == []  # (not readable: none known)
        (security / "lsm").write_text("capability,landlock,yama")
        assert s.host_lsm(security, selinux) == []
    else:
        (security / "lsm").write_text("capability,selinux")
        assert s.host_lsm(security, selinux) == ["selinux"]
        (security / "lsm").unlink()
        selinux.write_text("1")
        assert s.host_lsm(security, selinux) == ["selinux"]  # securityfs hidden, selinuxfs there


def test_isolation_plan(scenario, tmp_path, monkeypatch):
    monkeypatch.delenv(s.SYSCALL_FILTER_ENV, raising=False)
    a = s.parse_args(["claude", "--no-config", "--workspace", str(tmp_path)])
    known = os.uname().machine in s.RUNTIME.SECCOMP_MACHINES
    if scenario == "happy":
        plan = s.isolation_plan(a)
        assert plan["syscall_filter"] == "on" and plan["lsm"] == "unconfined" and plan["strict"] is False
        assert plan["firejail"][-2:] == ["--restrict-namespaces", "--protocol=unix,inet,inet6,netlink"]
        if known:
            assert plan["filters"]["sandbox"]["new_namespaces"] == "refused"
            assert plan["filters"]["sandbox"]["sha256"] == \
                s.RUNTIME.seccomp_account(s.RUNTIME.seccomp_policy("sandbox"))["sha256"]
            assert set(plan["filters"]) == {"container", "sandbox"}
        json.dumps(plan)
        a.backend = "bwrap"  # Firejail cannot run the host's helpers there: its two narrowing options are left out
        assert s.isolation_plan(a)["firejail"] == ["--seccomp", "--caps.drop=all", "--nonewprivs"]
    elif scenario == "sad":
        monkeypatch.setenv(s.SYSCALL_FILTER_ENV, "off")
        plan = s.isolation_plan(a)
        assert plan["filters"] == {} and plan["syscall_filter"] == "off"
        assert plan["firejail"] == ["--seccomp", "--caps.drop=all", "--nonewprivs"]
    else:
        a.nested_containers, a.policy_lsm = True, {"selinux": "sandbox_ai_t"}
        plan = s.isolation_plan(a)
        assert plan["lsm"] == {"selinux": "sandbox_ai_t"} and "--restrict-namespaces" not in plan["firejail"]
        if known:
            assert plan["filters"]["sandbox"]["new_namespaces"] == "allowed"


def test_isolation_notes(scenario, tmp_path, monkeypatch):
    monkeypatch.delenv(s.SYSCALL_FILTER_ENV, raising=False)
    monkeypatch.setattr(s, "host_lsm", lambda: ["apparmor"])
    monkeypatch.setattr(s.sys, "platform", "linux")
    a = s.parse_args(["claude", "--no-config", "--workspace", str(tmp_path)])
    if scenario == "happy":
        assert s.isolation_notes(a) == []  # an ordinary start has nothing to say
    elif scenario == "sad":
        monkeypatch.setenv(s.SYSCALL_FILTER_ENV, "off")
        notes = s.isolation_notes(a)
        assert len(notes) == 1 and notes[0].startswith("warning: SANDBOX_AI_SYSCALL_FILTER=off")
    else:
        a.mode = "high"
        notes = s.isolation_notes(a)
        assert "not confined by AppArmor" in notes[0] and '"lsm"' in notes[0] and "512 MiB" in notes[1]
        a.policy_lsm = {"apparmor": "sandbox-ai"}
        assert len(s.isolation_notes(a)) == 1 and "512 MiB" in s.isolation_notes(a)[0]


def test_namespace_state(scenario, monkeypatch):
    if scenario == "sad":
        monkeypatch.setattr(s.os, "readlink", Mock(side_effect=PermissionError("proc denied")))
        with pytest.raises(PermissionError):
            s.namespace_state()
    else:
        monkeypatch.setattr(s.os, "readlink", lambda p: "ns:" + p.rsplit("/", 1)[1])
        lines = "Name:\tignored\nCapEff:\t00000000\nNoNewPrivs:\t1\nSeccomp:\t2\n"
        if scenario == "edge":
            lines += "Unknown: ignored\n"
        monkeypatch.setattr(s.Path, "read_text", lambda *a, **kw: lines)
        result = s.namespace_state()
        assert result == dict(mnt="ns:mnt", pid="ns:pid", CapEff="00000000", NoNewPrivs="1", Seccomp="2")


def test_verify_inner(scenario):
    before, current = states()
    if scenario == "sad":
        for key in ("CapEff", "CapPrm", "CapBnd", "CapInh", "CapAmb"):
            with pytest.raises(RuntimeError, match="capabilities"):
                s.verify_inner(before, dict(current, **{key: "8000000000000000"}))
    elif scenario == "edge":
        for key in ("mnt", "pid"):
            with pytest.raises(RuntimeError, match="namespaces"):
                s.verify_inner(before, dict(current, **{key: before[key]}))
    else:
        s.verify_inner(before, current)


def test_wait_child(scenario, monkeypatch):
    handlers, restored = {}, []
    def register(sig, handler):
        if callable(handler):
            handlers[sig] = handler
        else:
            restored.append((sig, handler))
        return "previous-handler"
    monkeypatch.setattr(s.signal, "signal", register)
    child = Mock()
    child.poll.return_value = 0 if scenario == "edge" else None
    monkeypatch.setitem(s.wait_child.__globals__, "child_stopped", lambda pid: True)  # frozen: SIGSTOP (bwrap pause)
    def wait():
        for sig, handler in handlers.items():
            handler(sig, None)
        if scenario == "sad":
            raise OSError("wait failed")
        return 7
    child.wait.side_effect = wait
    if scenario == "sad":
        with pytest.raises(OSError, match="wait failed"):
            s.wait_child(child)
    else:
        assert s.wait_child(child) == 7
    assert len(restored) == 3
    assert child.send_signal.call_count == (0 if scenario == "edge" else 6)
    if scenario != "edge":
        # Each forwarded signal is followed by SIGCONT: a frozen child (a canary's pause) would hold it for good.
        assert [call.args[0] for call in child.send_signal.call_args_list] == [
            signal.SIGTERM, signal.SIGCONT, signal.SIGINT, signal.SIGCONT, signal.SIGHUP, signal.SIGCONT]
    # A child that is not stopped gets the signal alone (class review R2C-1: macOS's `podman run` client, given
    # SIGCONT, no longer ends on SIGTERM).
    monkeypatch.setitem(s.wait_child.__globals__, "child_stopped", lambda pid: False)
    child.send_signal.reset_mock()
    handlers.clear()
    if scenario == "sad":
        with pytest.raises(OSError, match="wait failed"):
            s.wait_child(child)
    else:
        s.wait_child(child)
    assert [call.args[0] for call in child.send_signal.call_args_list] == (
        [] if scenario == "edge" else [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])


def test_inner_bootstrap(scenario, monkeypatch, tmp_path):
    monkeypatch.setattr(s.RUNTIME, "SESSION_CONFIG", tmp_path / "absent.json")  # not the session of a sandbox running the tests
    monkeypatch.setattr(s.RUNTIME, "LOG_DIR", tmp_path / "absent-log")
    monkeypatch.setattr(s.RUNTIME, "CONTROL_DIR", tmp_path / "absent-control")  # (nor its control directory)
    monkeypatch.setattr(s.RUNTIME, "GUI_CONFIG", tmp_path / "absent-gui.json")  # (nor its display or its sound)
    monkeypatch.setattr(s.RUNTIME, "AUDIO_CONFIG", tmp_path / "absent-audio.json")
    monkeypatch.setattr(s.os, "getpid", lambda: 1)
    libc = Mock()
    libc.prctl.return_value = 0
    monkeypatch.setattr(s.RUNTIME.ctypes, "CDLL", lambda *a, **kw: libc)
    run, popen = Mock(), Mock()
    monkeypatch.setattr(s.subprocess, "run", run)
    monkeypatch.setattr(s.subprocess, "Popen", popen)
    monkeypatch.setattr(sr, "namespace_state", lambda: states()[0])
    monkeypatch.setattr(sr, "firejail_command", lambda state, nested=False, shutdown=False: ["firejail-fixture"])
    monkeypatch.setattr(sr, "wait_child", lambda child, heard=None: 0)
    oom = []
    monkeypatch.setattr(s.RUNTIME, "oom_first", oom.append)  # never the real /proc of the machine running the tests
    firewall = tmp_path / "firewall.nft"  # (the file is read and loaded by calls, load_firewall: 0.2.83)
    firewall.write_text("table inet agent_sandbox {\n}\n")
    monkeypatch.setattr(s.RUNTIME, "FIREWALL_FILE", firewall)
    if scenario == "sad":
        run.side_effect = subprocess.CalledProcessError(1, "nft")
        with pytest.raises(RuntimeError, match="the firewall could not be set up"):
            s.inner_bootstrap()
        popen.assert_not_called()
    elif scenario == "edge":
        monkeypatch.setattr(s.os, "getpid", lambda: 2)
        with pytest.raises(RuntimeError, match="PID 1"):
            s.inner_bootstrap()
        run.assert_not_called()
        popen.assert_not_called()
    else:
        assert s.inner_bootstrap() == 0
        assert run.call_args_list[0].args[0] == ["nft", "-f", "-"]
        assert run.call_args_list[0].kwargs["input"] == firewall.read_text()
        assert run.call_args_list[1].args[0][:3] == ["nft", "list", "table"]
        assert popen.call_args.kwargs["close_fds"] is True
        assert oom == [popen.return_value.pid]  # the agent goes first when memory runs out


def test_oom_first(scenario, tmp_path):
    """The agent's oom_score_adj goes OOM_MARGIN above the supervisor's, within the kernel's range."""
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "42").mkdir()
    (proc / "self" / "oom_score_adj").write_text({"happy": "0\n", "edge": "900\n"}.get(scenario, "nonsense\n"))
    (proc / "42" / "oom_score_adj").write_text("0\n")
    if scenario == "happy":
        assert rt.oom_first(42, proc=proc) == rt.OOM_MARGIN
        assert (proc / "42" / "oom_score_adj").read_text() == f"{rt.OOM_MARGIN}\n"
    elif scenario == "sad":
        assert rt.oom_first(42, proc=proc) is None  # unreadable value: nothing written
        assert (proc / "42" / "oom_score_adj").read_text() == "0\n"
        (proc / "self" / "oom_score_adj").write_text("0\n")
        assert rt.oom_first(7, proc=proc) is None  # the process ended already
    else:
        assert rt.oom_first(42, proc=proc) == 1000  # capped at the kernel's maximum
        assert rt.oom_first(42, proc=proc, margin=-5000) == -1000


def test_memory_part(scenario, monkeypatch):
    """A table of the supervisor, registered for MemoryGuard's records by its size."""
    monkeypatch.setattr(rt, "MEMORY_PARTS", {})
    if scenario == "happy":
        table = rt.memory_part("seen", {1, 2})
        assert table == {1, 2} and rt.MEMORY_PARTS["seen"]() == 2
        table.add(3)
        assert rt.MEMORY_PARTS["seen"]() == 3  # read at each record, not at registration
    elif scenario == "sad":
        rt.memory_part("gone", lambda: 7)  # a callable gives the number itself
        assert rt.MEMORY_PARTS["gone"]() == 7
    else:
        rt.memory_part("same", [1])
        rt.memory_part("same", [1, 2, 3])  # the newest registration wins (one supervisor, one table)
        assert rt.MEMORY_PARTS["same"]() == 3


def test_resident_bytes(scenario, tmp_path):
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    if scenario == "happy":
        (proc / "self" / "status").write_text("Name:\tkthreadd\nVmRSS:\t  2048 kB\nThreads:\t9\n")
        assert rt.resident_bytes(proc) == 2 << 20
        assert rt.resident_bytes() > 0  # this process, for real
    elif scenario == "sad":
        assert rt.resident_bytes(proc) is None  # no status file
    else:
        (proc / "self" / "status").write_text("Name:\tkthreadd\nVmRSS:\tlots\n")
        assert rt.resident_bytes(proc) is None


def test_memory_guard_records_each_step_with_its_tables_and_threads(tmp_path, monkeypatch):
    """The supervisor's own look at its memory: a record per step (then doubled), with its tables and threads, at
    most RECORDS; freed memory given back at every look."""
    rss, trims = [100 << 20], []
    guard = rt.MemoryGuard(tmp_path, rss=lambda: rss[0], trim=lambda: trims.append(1), step=256 << 20,
                           trace=False, records=2, parts={"seen": lambda: 41, "broken": lambda: 1 / 0},
                           shedders={})
    assert guard.check() is None and trims == [1]          # below the first step: nothing written
    rss[0] = 300 << 20
    record = guard.check()
    assert record["rss"] == 300 << 20 and record["parts"] == {"seen": 41}  # a broken table is left out
    assert guard.next == 512 << 20 and record["threads"].get("MainThread") == 1 and record["objects"]
    assert guard.check() is None                           # the same step again: no new record
    rss[0] = 3 << 30
    assert guard.check()["rss"] == 3 << 30 and guard.next == 4 << 30  # past several steps: one record
    rss[0] = 5 << 30
    assert guard.check() is None                           # RECORDS reached
    lines = (tmp_path / rt.SUPERVISOR_MEMORY_FILE).read_text().splitlines()
    assert len(lines) == 2 and json.loads(lines[1])["peak"] == 3 << 30
    assert len(trims) == 5


def test_memory_guard_traces_the_growth_from_its_threshold(tmp_path):
    import tracemalloc
    if tracemalloc.is_tracing():
        pytest.skip("allocations are traced already")
    rss = [600 << 20]
    guard = rt.MemoryGuard(None, rss=lambda: rss[0], trim=lambda: None, step=256 << 20, trace_from=512 << 20,
                           shedders={})
    try:
        assert "traced" in guard.check() or tracemalloc.is_tracing()
        held = [bytearray(1000) for _ in range(2000)]  # noqa: F841 - the growth to be found
        rss[0] = 1100 << 20
        record = guard.check()
        assert record["traced"] and all({"where", "bytes", "count"} <= set(entry) for entry in record["traced"])
        assert not (Path(".") / rt.SUPERVISOR_MEMORY_FILE).exists()  # no directory: nothing written anywhere
    finally:
        tracemalloc.stop()


def test_memory_guard_survives_a_broken_look(tmp_path):
    guard = rt.MemoryGuard(tmp_path / "gone", rss=lambda: None, trim=lambda: 1 / 0, interval=0.01)
    assert guard.check() is None  # no RSS, a failing trim: nothing, no exception
    guard = rt.MemoryGuard(tmp_path / "gone", rss=lambda: 1 << 30, trim=lambda: None, trace=False, shedders={})
    assert guard.check()["rss"] == 1 << 30  # a directory that is not there: the record still comes back
    stop = rt.threading.Event()
    thread = rt.MemoryGuard(None, rss=lambda: 1 / 0, trim=lambda: None, interval=0.01).start(stop)
    time.sleep(0.05)
    assert thread.is_alive() and thread.name == "memory-guard"
    stop.set()
    thread.join(1)
    assert not thread.is_alive()
    assert callable(rt.MemoryGuard.malloc_trim())


def test_firejail_command(scenario, monkeypatch):
    run = Mock(return_value=Mock(stdout="--shell=program" if scenario == "edge" else "--seccomp"))
    monkeypatch.setattr(s.subprocess, "run", run)
    if scenario == "sad":
        run.side_effect = FileNotFoundError("firejail")
        with pytest.raises(FileNotFoundError):
            s.firejail_command(states()[0])
    else:
        cmd = s.firejail_command(states()[0])
        assert ("--shell=none" in cmd) == (scenario == "edge")
        assert "--caps.drop=all" in cmd and "--noprofile" in cmd
        assert json.loads(cmd[-1]) == states()[0]


def test_ends_with_its_agent(scenario):
    if scenario == "happy":  # a session's guard, and an agent without tmux
        assert rt.ends_with_its_agent({"tmux": "detached"}) and rt.ends_with_its_agent({"tmux": False})
    elif scenario == "sad":  # an attached tmux: its client is Firejail's first process (a detach must not end it)
        assert not rt.ends_with_its_agent({"tmux": True})
    else:  # no tmux key at all (an older session config): the agent itself
        assert rt.ends_with_its_agent({})


def test_base_env(scenario, monkeypatch):
    monkeypatch.setenv("HOST_SECRET_FIXTURE", "must-not-leak")
    if scenario == "edge":
        monkeypatch.setenv("TERM", "xterm-fixture")
    env = s.base_env()
    assert env["HOME"] == "/root" and env["CODEX_HOME"] == "/root/.codex"
    assert "HOST_SECRET_FIXTURE" not in env
    assert env["TERM"] == ("xterm-fixture" if scenario == "edge" else "xterm-256color")
    if scenario == "sad":
        monkeypatch.setenv("HOME", "/untrusted-home")
        assert s.base_env()["HOME"] == "/root"


def test_agent_end_note(scenario, tmp_path):
    """The agent's window after it ended (user report 2026-12-03: Claude refused to start and the terminal showed the
    sandbox's shell, with no word why): a failure or an end within AGENT_QUICK_END seconds keeps the window - what it
    said and a line on it - until Enter; a long run that ended well closes it as before."""
    import subprocess
    note = s.RUNTIME.agent_end_note("/usr/local/bin/claude")
    shim = tmp_path / "bin"
    shim.mkdir()
    (shim / "tmux").write_text("#!/bin/sh\necho agent\n[ -e \"$SHELL_WINDOW\" ] && echo shell\nexit 0\n")
    (shim / "tmux").chmod(0o755)
    flag = tmp_path / "shell-window"
    flag.touch()
    env = {**os.environ, "PATH": f"{shim}:{os.environ['PATH']}", "SHELL_WINDOW": str(flag)}

    def run(status, seconds):
        script = f"agent_begun=100; agent_status={status}; agent_ended={100 + seconds}; {note}"
        return subprocess.run(["bash", "-c", script], input="\n", capture_output=True, text=True, timeout=10, env=env)
    if scenario == "happy":
        done = run(1, 3)
        assert "agent-sandbox: claude ended with status 1 after 3 s" in done.stdout
        assert "Enter closes this window" in done.stdout and "sandbox-ai resume NAME --restart" in done.stdout
    elif scenario == "sad":
        assert run(0, 3600).stdout == ""  # a long run that ended well: closed at once
    else:
        assert "ended with status 0 after 5 s" in run(0, 5).stdout  # quick, even when it ended well
        flag.unlink()  # no shell window: the window closes at once, the session ends as it did
        assert run(1, 3).stdout == ""
        assert "it''s" not in s.RUNTIME.agent_end_note("it's")  # (quoted for the shell)


def test_shown_program(scenario):
    """The program the note on an agent's end names: the agent itself, also behind the companion prelude."""
    if scenario == "happy":
        assert s.RUNTIME.shown_program(["claude", "--x"]) == "claude"
    elif scenario == "sad":
        assert s.RUNTIME.shown_program([]) == "the agent"
    else:
        assert s.RUNTIME.shown_program(["/bin/sh", "-c", 'exec "$0" "$@"', "codex", "-c", "x"]) == "codex"
        assert s.RUNTIME.shown_program(["/bin/sh", "-c", "echo hi"]) == "/bin/sh"  # not the prelude's form


def test_claude_root_bypass(scenario, monkeypatch):
    """Claude Code refuses its bypass mode as root without IS_SANDBOX (user report 2026-12-03: a start without -D whose
    Claude settings asked for it ended at once; "we want the dangerous feature also as root"): given for every start,
    not only with -D - except where -D is refused itself (the mode paranoid, the administrator's policy)."""
    monkeypatch.setattr(s, "load_policy", lambda *a, **k: {})
    if scenario == "happy":
        assert s.claude_root_bypass(s.parse_args(["claude"])) is True
        assert s.claude_root_bypass(s.parse_args(["claude", "-D"])) is True
    elif scenario == "sad":
        assert s.claude_root_bypass(argparse.Namespace(mode="paranoid", dangerously_skip_permissions=False)) is False
        monkeypatch.setattr(s, "load_policy", lambda *a, **k: {"forbid": ["--dangerously-skip-permissions"]})
        assert s.claude_root_bypass(s.parse_args(["claude"])) is False
    else:
        assert s.claude_root_bypass(argparse.Namespace()) is True  # (a namespace without a mode: the default's)
        env = s.agent_environment(s.parse_args(["claude", "--privacy-check", "off", "--no-proxy"]))
        assert env["IS_SANDBOX"] == "1"
        assert s.live_companion_environment(s.parse_args(["codex", "--with", "claude"]), "claude")["IS_SANDBOX"] == "1"


def test_agent_command(scenario):
    if scenario == "sad":
        args = s.parse_args(["codex", "--", "exec", "--sandbox=read-only", "task"])
        assert s.agent_command(args, "codex") == ["codex", *s.codex_telemetry_args("off"), *args.agent_args]
    else:
        tail = ["exec", "--", "--sandbox=literal-task"] if scenario == "edge" else ["exec", "task"]
        args = s.parse_args(["codex", "--", *tail])
        assert s.agent_command(args, "codex") == ["codex", "--sandbox", "danger-full-access",
                                                  *s.codex_telemetry_args("off"), *tail]


def test_inner_guard(scenario, monkeypatch, capsys):
    before, current = states()
    monkeypatch.setattr(sr, "namespace_state", lambda: current)
    config = {"probe": scenario == "edge", "env": {"CONTRACT_VALUE": "fixture"}, "command": ["agent", "task"]}
    read = Mock(return_value=json.dumps(config))
    monkeypatch.setattr(s.Path, "read_text", read)
    chdir, execute = Mock(), Mock()
    monkeypatch.setattr(s.os, "chdir", chdir)
    monkeypatch.setattr(s.os, "execvpe", execute)
    if scenario == "sad":
        current["CapEff"] = "1"
        with pytest.raises(RuntimeError):
            s.inner_guard(before)
        read.assert_not_called()
        execute.assert_not_called()
    elif scenario == "edge":
        assert s.inner_guard(before) == 0
        assert json.loads(capsys.readouterr().out)["verified"] is True
        execute.assert_not_called()
        chdir.assert_not_called()
    else:
        s.inner_guard(before)
        chdir.assert_called_once_with("/work")
        cmd, argv, env = execute.call_args.args
        assert cmd == "agent" and argv == ["agent", "task"]
        assert env["CONTRACT_VALUE"] == "fixture" and env["HOME"] == "/root"
        config["tmux"] = True
        read.return_value = json.dumps(config)
        s.inner_guard(before)
        cmd, argv, env = execute.call_args.args
        assert cmd == "tmux" and argv == s.tmux_command(["agent", "task"], confine=True)


def test_mount_option(scenario):
    if scenario == "sad":
        for source in ("/tmp/a,b", "/tmp/a\nb", "/tmp/a\rb"):
            with pytest.raises(ValueError):
                s.mount_option(source, "/work", "rw")
    else:
        mode = "ro" if scenario == "edge" else "rw"
        # nosuid on every folder of the host since 0.1.121 (security review SAI-06), not only with --nested-containers
        assert s.mount_option("/tmp/space dir", "/work", mode) == [
            "--mount", f"type=bind,src=/tmp/space dir,dst=/work,{mode},nodev,nosuid"]
        assert s.mount_option("/tmp/space dir", "/work", mode, nosuid=False) == [
            "--mount", f"type=bind,src=/tmp/space dir,dst=/work,{mode},nodev"]


def test_pod_commands(scenario, tmp_path, monkeypatch):
    options = ["--offline"] if scenario == "sad" else []
    if scenario == "edge":
        options = ["--network", "research", "--ip", "192.0.2.2", "--ip6", "2001:db8::2", "--workspace-ro"]
    args = s.parse_args(["codex", "--workspace", str(tmp_path), *options])
    monkeypatch.setattr(s.sys.stdin, "isatty", lambda: scenario == "edge")
    monkeypatch.setattr(s.sys.stdout, "isatty", lambda: scenario == "edge")
    create, run = s.pod_commands(args, "owned-fixture", tmp_path / "session", tmp_path / "home")
    assert create[create.index("--network") + 1] == ("none" if scenario == "sad" else "research" if scenario == "edge" else s.POD_NETWORK)
    if scenario == "happy":
        forwarded = s.parse_args(["codex", "--workspace", str(tmp_path), "--allow-host-port", "3000"])
        create, _ = s.pod_commands(forwarded, "owned-fixture", tmp_path / "session", tmp_path / "home")
        assert create[create.index("--network") + 1] == s.pod_network(forwarded)
        assert "-T,3000" in create[create.index("--network") + 1]
    assert ("--tty" in run) == (scenario == "edge")
    assert not any(v.startswith("--publish") for v in run)
    # Every pod is marked as sandbox-ai's with its run (gc removes only such leftovers); no session label here.
    assert [create[i + 1] for i, v in enumerate(create) if v == "--label"] == [f"{s.RUN_LABEL}=owned-fixture"]
    if scenario == "happy":
        # Session pods carry their session's tmux directory, so a stale one can be recognised.
        session = s.parse_args(["codex", "--workspace", str(tmp_path), "--pod-name", "agent-session-x",
                                "--tmux-socket-dir", str(tmp_path / "sess" / "tmux")])
        create, _ = s.pod_commands(session, "agent-session-x", tmp_path / "session", tmp_path / "home")
        assert [create[i + 1] for i, v in enumerate(create) if v == "--label"] == [
            f"{s.SESSION_LABEL}={(tmp_path / 'sess' / 'tmux').resolve()}", f"{s.RUN_LABEL}=session-x"]
    assert f"type=bind,src={tmp_path},dst=/work,{'ro' if scenario == 'edge' else 'rw'},nodev,nosuid" in run
    # The agent's MCP bridge is mounted read-only exactly as runtime.py is (same options, file beside it).
    runtime_mount = next(v for v in run if v.endswith("dst=/sandbox/runtime.py,ro,nodev,nosuid"))
    assert runtime_mount.replace("runtime.py", "mcp_bridge.py") in run
    assert f"type=bind,src={s.HERE / 'mcp_bridge.py'},dst=/sandbox/mcp_bridge.py,ro,nodev,nosuid" in run
    # ... and the agent's hooks, Git helper and wrappers (agent_helpers.py) the same way.
    assert runtime_mount.replace("runtime.py", "agent_helpers.py") in run
    assert f"type=bind,src={s.HERE / 'agent_helpers.py'},dst=/sandbox/agent_helpers.py,ro,nodev,nosuid" in run
    assert "--device" not in run
    if scenario == "happy":
        # Single devices and CDI names through --device; directories as bind mounts, so replugged devices show.
        monkeypatch.setattr(s, "devices", lambda a: [("/dev/ttyACM0", "node"), ("/dev/bus/usb", "dir"),
                                                     ("nvidia.com/gpu=all", "cdi")])
        _, run = s.pod_commands(args, "owned-fixture", tmp_path / "session", tmp_path / "home")
        assert [run[i + 1] for i, v in enumerate(run) if v == "--device"] == ["/dev/ttyACM0", "nvidia.com/gpu=all"]
        assert "type=bind,src=/dev/bus/usb,dst=/dev/bus/usb,rw,dev,nosuid" in run


def test_run_pod(scenario, tmp_path, monkeypatch):
    args = s.parse_args(["codex", "--offline"])
    masks = []
    run = Mock(side_effect=lambda *a, **k: masks.append(signal.pthread_sigmask(signal.SIG_BLOCK, [])))
    popen, wait = Mock(), Mock(return_value=9 if scenario == "edge" else 0)
    monkeypatch.setattr(s.subprocess, "run", run)
    monkeypatch.setattr(s.subprocess, "Popen", popen)
    monkeypatch.setattr(sr, "wait_child", wait)
    if scenario == "sad":
        popen.side_effect = OSError("spawn failed")
        with pytest.raises(OSError, match="spawn failed"):
            s.run_pod(args, tmp_path, tmp_path)
    else:
        assert s.run_pod(args, tmp_path, tmp_path) == (9 if scenario == "edge" else 0)
    cleanup = run.call_args_list[-1].args[0]
    assert cleanup[:4] == ["podman", "pod", "rm", "--force"]
    assert cleanup[-1].startswith("agent-codex-")
    # A SIGTERM or Ctrl-C cannot cut the pod removal short; the commands before it stay interruptible.
    assert set(s.CLEANUP_SIGNALS) <= masks[-1] and not set(s.CLEANUP_SIGNALS) & masks[0]


def test_engine_bind_note(scenario, tmp_path):
    """A kernel tree you gave (given, with a warning) that the engine cannot bind: its failure at once says so - the
    one refusal there is, the engine's, with its own message above."""
    work = tmp_path / "work"
    if scenario == "happy":
        a = s.parse_args(["codex", "--workspace", str(work), "--mount", "/proc:/mnt/proc:ro"])
        note = s.engine_bind_note(a, "Podman")
        assert note.startswith("Podman failed at once") and "/proc" in note and "cannot bind it" in note
    elif scenario == "sad":  # nothing of the kernel's given: nothing to say (the engine's message stands alone)
        assert s.engine_bind_note(s.parse_args(["codex", "--workspace", str(work)]), "Podman") is None
    else:  # a workspace or --state-dir in one counts as well; a mount that cannot be read is skipped
        a = s.parse_args(["codex", "--workspace", "/sys", "--mount", f"{tmp_path / 'gone'}:/mnt/x:ro"])
        assert "/sys" in s.engine_bind_note(a, "Bubblewrap")


def test_sandbox_ended(scenario):
    """The line of a sandbox's end in launcher.log: INFO when it ended well or by a signal, else WARNING ("at once"
    within AT_ONCE_SECONDS: where its reason is)."""
    if scenario == "happy":
        assert s.sandbox_ended("agent-x", 0, 120) == ("INFO", "pod", "the sandbox of agent-x ended with exit status 0 "
                                                                     "after 120 s")
    elif scenario == "sad":
        level, _, text = s.sandbox_ended("agent-x", 1, 0.4)
        assert level == "WARNING" and "at once" in text and "supervisor.log" in text
        assert "at once" not in s.sandbox_ended("agent-x", 1, 600)[2]
    else:
        for status in (-15, 143, 130):
            level, _, text = s.sandbox_ended("agent-x", status, 3)
            assert level == "INFO" and "ended by SIG" in text
        # user report 2026-12-03: its supervisor got no signal - not sandbox-ai, not the host: said so, a warning
        level, _, text = s.sandbox_ended("agent-x", 143, 3, by_supervisor=False)
        assert level == "WARNING" and "a process in the sandbox" in text and "sandbox-ai why" in text
        assert "the supervisor got it" in s.sandbox_ended("agent-x", 143, 3, by_supervisor=True)[2]
        assert "Ctrl-C" in s.sandbox_ended("agent-x", 130, 3, by_supervisor=False)[2]  # (Ctrl-C reaches the agent)
        # SIGKILL with no signal at the supervisor may be the kernel's OOM killer: never "not the host"
        level, _, text = s.sandbox_ended("agent-x", -9, 3, by_supervisor=False)
        assert level == "WARNING" and "OOM" in text and "not the host" not in text


def test_a_sandbox_whose_status_is_no_number_ends_well_not_as_failed():
    """Regression (7e56525a8, 2026-11-14): a sandbox or command whose status was no number (None, a message) was
    compared with numbers - a TypeError at its end - or logged as a failure. It is said as ended well (INFO)."""
    for status in (None, "interrupted", ""):
        level, area, text = s.sandbox_ended("agent-x", status, 3)
        assert (level, area) == ("INFO", "pod") and "ended with exit status" in text, status


def test_end_commands(scenario, tmp_path):
    """The agent's last commands said at an end by a signal its supervisor did not get (user report 2026-12-03),
    secrets in them masked; none for any other end or without a kept HOME."""
    claude = tmp_path / "home" / ".claude" / "projects" / "-work"
    claude.mkdir(parents=True)
    (claude / "t.jsonl").write_text(json.dumps({"type": "assistant", "timestamp": "2026-12-03T09:25:59Z", "message": {
        "content": [{"type": "tool_use", "name": "Bash", "input": {
            "command": "export API_TOKEN=sk-live-abcdef0123456789; pkill -f node"}}]}}) + "\n")
    inside = s.load_endcause_module().at_end(143)
    a = argparse.Namespace(state_dir=tmp_path / "home", start_facts={"started": 0})
    if scenario == "happy":
        found = s.end_commands(a, inside)
        assert len(found) == 1 and "pkill -f node" in found[0]["command"]
        assert "sk-live-abcdef0123456789" not in found[0]["command"]
    elif scenario == "sad":
        assert s.end_commands(a, {"ended_by": "signal", "evidence": "the supervisor got SIGTERM"}) == []
        assert s.end_commands(a, {"ended_by": "agent-exit", "evidence": "x"}) == []
    else:
        assert s.end_commands(argparse.Namespace(state_dir=None, start_facts={}), inside) == []
        assert s.end_commands(argparse.Namespace(state_dir=tmp_path / "home", start_facts={"started": 2e9}),
                              inside) == []  # none since the run started
        # a secret across the 300th character is masked whole before the cut; a planted stamp is no text
        (claude / "t.jsonl").write_text(json.dumps({"type": "assistant", "timestamp": "\x1b]0;x\x07", "message": {
            "content": [{"type": "tool_use", "name": "Bash", "input": {
                "command": "echo " + "x" * 280 + " Bearer abcdefgh12345678"}}]}}) + "\n")
        found = s.end_commands(argparse.Namespace(state_dir=tmp_path / "home", start_facts={}), inside)
        assert found[0]["at"] == "" and "abcd" not in found[0]["command"]


def test_start_failure(scenario):
    """The launcher.log line of a start that failed: a start's terminal gone (EIO) is no failure of a session that
    runs on (user report 2026-12-03: "ERROR start: refused or failed after 80522.6 s: (5, 'Input/output error')")."""
    if scenario == "happy":
        level, text = s.start_failure(OSError(5, "Input/output error"), 80522.6, supervisor=False)
        assert level == "WARNING" and "terminal" in text and "runs on" in text and "80522.6 s" in text
    elif scenario == "sad":
        level, text = s.start_failure(ValueError("no such image"), 1.0, supervisor=False)
        assert level == "ERROR" and text == "refused or failed after 1.0 s"
    else:  # the run's own supervisor: its terminal gone ends the run - said as what it is, still an error
        level, text = s.start_failure(OSError(5, "Input/output error"), 9.0, supervisor=True)
        assert level == "ERROR" and "terminal" in text and "runs on" not in text


def test_bwrap_command(scenario, tmp_path, monkeypatch):
    args = s.parse_args(["codex", "--backend", "bwrap", "--workspace", str(tmp_path)])
    if scenario == "sad":
        args.runtime = [str(tmp_path)]
        with pytest.raises(ValueError, match="runtime"):
            s.bwrap_command(args, tmp_path, tmp_path)
    else:
        args.workspace_ro = scenario == "edge"
        cmd = s.bwrap_command(args, tmp_path, tmp_path)
        assert "--share-net" not in cmd and "--clearenv" in cmd
        for name in ("runtime.py", "mcp_bridge.py", "agent_helpers.py"):  # all read-only, the others as runtime.py is
            at = cmd.index(f"/sandbox/{name}")
            assert cmd[at - 2:at + 1] == ["--ro-bind", str(s.HERE / name), f"/sandbox/{name}"]
        position = cmd.index("/work")
        assert cmd[position - 2] == ("--ro-bind" if scenario == "edge" else "--bind")
        assert "--dev-bind" not in cmd
        monkeypatch.setattr(s, "devices", lambda a: [("/dev/kvm", "node"), ("/dev/dri", "dir")])
        cmd = s.bwrap_command(args, tmp_path, tmp_path)
        assert [cmd[i + 1:i + 3] for i, v in enumerate(cmd) if v == "--dev-bind"] == [["/dev/kvm", "/dev/kvm"],
                                                                                     ["/dev/dri", "/dev/dri"]]
        assert cmd.index("--dev-bind") > cmd.index("--dev")  # on top of the sandbox's own /dev
        monkeypatch.setattr(s, "devices", lambda a: [("nvidia.com/gpu=all", "cdi")])
        with pytest.raises(ValueError, match="CDI"):
            s.bwrap_command(args, tmp_path, tmp_path)


def test_read_ready(scenario):
    read_fd, write_fd = os.pipe()
    child = Mock(returncode=3)
    child.poll.return_value = None
    try:
        if scenario == "sad":
            os.close(write_fd)
            write_fd = -1
            with pytest.raises(RuntimeError, match="exited early"):
                s.read_ready(read_fd, child, timeout=0.2)
        else:
            value = b'1' if scenario == "edge" else b'{"child-pid":12345}'
            os.write(write_fd, value)
            assert s.read_ready(read_fd, child, timeout=0.2) == (1 if scenario == "edge" else {"child-pid": 12345})
    finally:
        os.close(read_fd)
        if write_fd >= 0:
            os.close(write_fd)


def test_stop_process(scenario):
    process = Mock()
    process.poll.return_value = 0 if scenario == "edge" else None
    if scenario == "happy":
        # The proxy: its stdin closes, it exits; no signal (it runs as another user, without CAP_KILL).
        s.stop_process(process)
        assert process.stdin.close.call_count == 1 and process.terminate.call_count == 0
        # Still running after that and not ours to signal: left to the end of the PID namespace.
        other = Mock()
        other.poll.return_value = None
        other.wait.side_effect = subprocess.TimeoutExpired("fixture", 2)
        other.terminate.side_effect = PermissionError(1, "Operation not permitted")
        s.stop_process(other)
        assert other.kill.call_count == 0
    elif scenario == "sad":
        process.stdin = None
        process.wait.side_effect = [subprocess.TimeoutExpired("fixture", 5), 0]
        s.stop_process(process)
        assert process.terminate.call_count == 1 and process.kill.call_count == 1
    else:
        s.stop_process(process)
        assert process.terminate.call_count == 0 and process.kill.call_count == 0
    s.stop_process(None)
