"""The security review of 2026-12-21 (a run's own review: sandbox, MCP servers, agent layer), its sandbox-ai findings.

G-04: a process in an MCP server's container made a user namespace, and with it every capability in there (mount,
netfilter netlink, packet sockets): the kernel's whole attack surface for an escape, although the catalog's images
are built on the word that "the container does not grant" user namespaces (servers/playwright, chrome-devtools,
gowitness: Chromium with --no-sandbox). Podman's default filter allows them; sandbox-ai's own filter for the
containers (mcp_seccomp_profile) refuses them, Bubblewrap's servers get --disable-userns where bwrap has it.
"""
import json
import os
from pathlib import Path

import pytest

import test_mcp as tm
from test_mcp import isolated  # noqa: F401  (fixture)
from test_mcp_rootfs import data_home, definition, r  # noqa: F401  (fixture, helpers)

m, s = tm.m, tm.s
rt = m.launcher().RUNTIME
DIGEST = tm.DIGEST
CLONE_NEWUSER = 0x10000000


def image_definition(**extra):
    return m.validated_image({"image": f"ghcr.io/a/b@{DIGEST}", "network": "none", **extra}, "t")


def seccomp_flag(command):
    found = [flag for flag in command if flag.startswith("--security-opt=seccomp=")]
    assert len(found) <= 1
    return found[0].split("=", 2)[2] if found else None


# --- G-04: the containers' filter --------------------------------------------------------------------------------------

def refusals(profile):
    """{call: [rule]} of PROFILE's rules that do not allow."""
    found = {}
    for rule in profile["syscalls"]:
        assert rule["action"] == "SCMP_ACT_ERRNO"
        for name in rule["names"]:
            found.setdefault(name, []).append(rule)
    return found


def test_the_profile_refuses_a_user_namespace_and_keeps_the_rest_open():
    profile = rt.mcp_seccomp_profile()
    assert profile["defaultAction"] == "SCMP_ACT_ALLOW"
    # every architecture a server's process may call with: x86-64 and its 32-bit calls, arm64 and its 32-bit calls
    arches = {entry["architecture"]: set(entry["subArchitectures"]) for entry in profile["archMap"]}
    assert arches == {"SCMP_ARCH_X86_64": {"SCMP_ARCH_X86", "SCMP_ARCH_X32"}, "SCMP_ARCH_AARCH64": {"SCMP_ARCH_ARM"}}
    refused = refusals(profile)
    for call in ("clone", "unshare"):  # only with CLONE_NEWUSER: a thread, a fork, a plain unshare stay
        (rule,) = refused[call]
        assert rule["errnoRet"] == 1 and rule["args"] == [
            {"index": 0, "value": CLONE_NEWUSER, "valueTwo": CLONE_NEWUSER, "op": "SCMP_CMP_MASKED_EQ"}]
    (clone3,) = refused["clone3"]  # its flags are in memory, no filter reads them: ENOSYS, and the C library uses clone
    assert clone3["errnoRet"] == 38 and "args" not in clone3
    for call in ("setns", "keyctl", "bpf", "userfaultfd", "io_uring_setup", "perf_event_open", "mount", "syslog"):
        assert call in refused and "args" not in refused[call][0], call
    # what Podman's own filter gives every container, and servers use: debuggers (frida, radare2), NUMA, Linux AIO
    for call in ("ptrace", "process_vm_readv", "personality", "mbind", "io_submit", "vmsplice"):
        assert call not in refused, call


def test_image_servers_run_with_the_profile(tmp_path, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_SYSCALL_FILTER", raising=False)
    command = m.image_command(m.server_network("t", image_definition()))
    path = seccomp_flag(command)
    assert path and command.index(f"--security-opt=seccomp={path}") < command.index(f"ghcr.io/a/b@{DIGEST}")
    # in sandbox-ai's data folder (on macOS in the HOME the podman machine has at the same path)
    assert Path(path).parent == tmp_path / "data" / "sandbox-ai" / "seccomp"
    assert json.loads(Path(path).read_text()) == rt.mcp_seccomp_profile()
    assert Path(path).stat().st_mode & 0o777 == 0o644
    # the same file again (by its content's digest), not a new one per connection
    assert seccomp_flag(m.image_command(m.server_network("t", image_definition()))) == path
    assert len(list(Path(path).parent.iterdir())) == 1


def test_a_changed_or_linked_profile_file_is_written_anew(tmp_path, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_SYSCALL_FILTER", raising=False)
    path = Path(m.seccomp_profile_file())
    path.write_text('{"defaultAction": "SCMP_ACT_ALLOW", "syscalls": []}')
    assert Path(m.seccomp_profile_file()) == path and json.loads(path.read_text()) == rt.mcp_seccomp_profile()
    path.unlink()
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text("{}")
    path.symlink_to(elsewhere)
    assert Path(m.seccomp_profile_file()) == path and not path.is_symlink()
    assert elsewhere.read_text() == "{}"


def test_the_filter_switch_turns_it_off(monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SYSCALL_FILTER", "off")  # the human's switch for sandbox-ai's own filters
    assert m.seccomp_profile_file() is None
    assert seccomp_flag(m.image_command(m.server_network("t", image_definition()))) is None


def test_a_profile_that_cannot_be_written_starts_the_server_with_podmans_filter(tmp_path, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_SYSCALL_FILTER", raising=False)
    (tmp_path / "data" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "data" / "sandbox-ai" / "seccomp").write_text("a file in the way")
    said = []
    monkeypatch.setattr(m.LOG, "warning", lambda *args, **kwargs: said.append(args))
    assert seccomp_flag(m.image_command(m.server_network("t", image_definition()))) is None
    assert said and "user namespaces" in " ".join(str(part) for part in said[0])


def test_bubblewrap_servers_get_no_user_namespace_where_bwrap_can(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "bwrap_help", lambda: "usage: bwrap ...\n    --disable-userns  Disable further use of user namespaces")
    args = r.bwrap_args(definition(tmp_path), {})
    assert "--disable-userns" in args and args.index("--unshare-user") < args.index("--disable-userns")
    monkeypatch.setattr(r, "bwrap_help", lambda: "usage: bwrap ...\n    --unshare-user")  # bwrap before 0.8
    assert "--disable-userns" not in r.bwrap_args(definition(tmp_path), {})
    monkeypatch.setattr(r, "bwrap_help", lambda: "")  # (no bwrap here: the start says so elsewhere)
    assert "--disable-userns" not in r.bwrap_args(definition(tmp_path), {})
    monkeypatch.setattr(r, "bwrap_help", lambda: "--disable-userns")
    monkeypatch.setenv("SANDBOX_AI_SYSCALL_FILTER", "off")
    assert "--disable-userns" not in r.bwrap_args(definition(tmp_path), {})


# --- G-05: claude.ai's connectors (Gmail, Drive, Calendar, Claude Docs, artifacts) off in the sandbox --------------------
#
# Their calls go to claude.ai's MCP proxy, past sandbox-ai's gateway: no rules, approvals, pins or taint. Off by default
# (Claude Code's managed settings, which the agent cannot change); --claude-connectors at a start, `sandbox-ai kits
# connectors START on` while it runs (tests/test_kits_live.py).

def managed_env(args):
    a = s.parse_args(args)
    files = s.telemetry_guard_files(a, s.hook_files(a))
    return json.loads(files["claude-code/managed-settings.json"])["env"]


def test_claude_connectors_are_off_unless_the_human_turns_them_on():
    assert managed_env(["claude"])["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
    assert "ENABLE_CLAUDEAI_MCP_SERVERS" not in managed_env(["claude", "--claude-connectors"])
    # a Claude Code --with (in the same sandbox, the same managed settings) too
    assert managed_env(["codex", "--with", "claude"])["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
    # telemetry stays pinned off either way
    assert managed_env(["claude", "--claude-connectors"])["DISABLE_TELEMETRY"] == "1"


def test_turning_them_on_at_a_start_is_said():
    a = s.parse_args(["claude", "--claude-connectors"])
    assert any("bypass" in note and "claude.ai" in note for note in s.claude_connector_notes(a))
    assert s.claude_connector_notes(s.parse_args(["claude"])) == []
    assert s.claude_connector_notes(s.parse_args(["codex", "--claude-connectors"])) == []  # (no Claude Code there)


# --- G-09: the CA bundle the sandbox's tools trust is not the agent's to change -----------------------------------------

def test_firejail_keeps_the_session_ca_read_only(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setattr(rt, "CA_DIR", tmp_path / "sandbox-ca")
    monkeypatch.setattr(rt.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "--shell=none\n", ""))
    assert f"--read-only={tmp_path / 'sandbox-ca'}" not in rt.firejail_command({})  # (no proxy: no CA)
    (tmp_path / "sandbox-ca").mkdir()
    command = rt.firejail_command({})
    assert f"--read-only={tmp_path / 'sandbox-ca'}" in command
    assert command.index(f"--read-only={tmp_path / 'sandbox-ca'}") < command.index("/sandbox/runtime.py")
