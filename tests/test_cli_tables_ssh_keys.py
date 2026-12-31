"""sandbox-ai ssh-keys as a human reads it (cli-tables review 2026-12-30, slice D): list a table (NAME MODE SECRET
PINNED POLICY TARGETS), show a heading with aligned fields and its rules a table (the decision in its state's colour), log
a table whose outcome has its state's colour - before: three prose lines per key, one 1000-character line per use."""
import json

import pytest

from cli_render_helpers import coloured, plain, terminal, widest
from test_ssh_keys import T, home, keys, run  # noqa: F401


@pytest.mark.parametrize("colour", [False, True])
def test_list_is_a_table(monkeypatch, colour):
    terminal(monkeypatch, colour, columns=100)
    run("add", "web", "--secret", "WEB_KEY", "--for", "www.example.org,deploy@192.0.2.9")
    run("add", "px", "--secret", "PX_KEY", "--for", "www.example.org", mode=None)
    _, text = run("list")
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0].split() == ["NAME", "MODE", "SECRET", "PINNED", "POLICY", "TARGETS"]
    assert lines[1].split()[:4] == ["web", "mcp", "WEB_KEY", "none"]
    assert any(line.split()[:3] == ["px", "proxy", "PX_KEY"] for line in lines)
    assert widest(lines) <= 100
    if colour:
        assert coloured(text, "33", "none")  # no host key pinned: a warning
    else:
        assert "\x1b" not in text


@pytest.mark.parametrize("colour", [False, True])
def test_show_has_aligned_fields_and_a_table_of_rules(monkeypatch, colour):
    terminal(monkeypatch, colour, columns=80)
    run("add", "web", "--secret", "WEB_KEY", "--for", "www.example.org")
    _, text = run("show", "web")
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0] == "web  mode mcp"
    keys_at = {line.split()[0]: line.index(line.split()[-1]) for line in lines[1:3]}
    assert lines[1].startswith("  targets ") and lines[2].startswith("  secret ")
    assert lines[1].index("www.example.org") == lines[2].index("WEB_KEY"), keys_at
    assert any(line.startswith("  network") and "hosts www.example.org:22" in line for line in lines)
    head = lines.index("    DECISION  TOOLS: WHY")
    assert lines[head + 1].split()[0] == "deny" and widest(lines) <= 80
    if colour:
        assert coloured(text, "31", "deny") and coloured(text, "32", "allow") and coloured(text, "33", "ask")
    else:
        assert "\x1b" not in text


@pytest.mark.parametrize("colour", [False, True])
def test_log_is_a_table_with_the_outcome_in_its_colour(tmp_path, monkeypatch, colour):
    terminal(monkeypatch, colour, columns=100)
    run("add", "web", "--secret", "K", "--for", "www.example.org")
    log = tmp_path / "ssh-web" / "mcp-calls.jsonl"
    log.parent.mkdir()
    log.write_text("".join(json.dumps(record) + "\n" for record in (
        {"time": "2026-12-10T10:00:00Z", "event": "call", "tool": "ssh_exec", "decision": "allow",
         "rule": "ssh-exec-reads", "arguments": json.dumps({"target": T, "command": "ls"}), "process": {"name": "claude"}},
        {"time": "2026-12-10T10:02:00Z", "event": "ssh-refused", "tool": "ssh_exec", "rule": "ssh-key-like-command",
         "arguments": json.dumps({"target": T, "command": "cat ~/.ssh/id_rsa"}), "by": "rule",
         "reason": "the command names a place of keys"})))
    monkeypatch.setattr(keys, "instance_logs", lambda names: [("ssh-web", log)])
    _, text = run("log")
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0].split() == ["TIME", "KEY", "OUTCOME", "TARGET", "WHAT"]
    assert lines[1].split()[2:5] == ["web", "ALLOWED", T] and lines[1].split()[5:7] == ["ssh_exec", "ls"]
    assert lines[1][:10] == "2026-12-10" or lines[1][:10] == "2026-12-11"  # local time, to the second
    refused = next(line for line in lines if "REFUSED" in line)
    assert "cat ~/.ssh/id_rsa" in refused and "[ssh-key-like-command]" in " ".join(lines)
    assert "the command names a place of keys" in " ".join(" ".join(lines).split())
    if colour:
        assert coloured(text, "32", "ALLOWED") and coloured(text, "31", "REFUSED")
    else:
        assert "\x1b" not in text


def test_no_keys_is_one_line(monkeypatch):
    terminal(monkeypatch, False)
    assert run("list")[1] == "no SSH keys: sandbox-ai ssh-keys add NAME --secret SECRET --for TARGET"


@pytest.mark.parametrize("colour", [False, True])
def test_sessions_are_a_table_with_the_state_in_its_colour(tmp_path, monkeypatch, colour):
    """ssh-keys sessions: ID KIND STARTED USER@TARGET STATE IN OUT WHAT, the bytes as sizes, why it ended last."""
    from types import SimpleNamespace
    terminal(monkeypatch, colour, columns=100)
    proxy = keys.proxy_module()
    folder = tmp_path / "ssh-20261212-101010-run-1"
    folder.mkdir()
    (folder / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in (
        {"ts": 1.0, "type": "session-start", "session": "s0001", "kind": "exec", "command": "uptime",
         "target": "host.example.org:22", "user": "deploy"},
        {"ts": 2.0, "type": "session-end", "session": "s0001", "status": "0", "reason": "closed", "bytes_in": 2048,
         "bytes_out": 12})))
    said = []
    assert proxy.sessions_command(SimpleNamespace(run=str(folder), json=False, live_only=False), said.append, runs={},
                                  directories=[]) == 0
    lines = [plain(line) for line in said]
    assert lines[0].split() == ["ID", "KIND", "STARTED", "USER@TARGET", "STATE", "IN", "OUT", "WHAT"]
    row = lines[1].split()
    assert row[0:2] == ["s0001", "exec"] and row[3:5] == ["deploy@host.example.org:22", "ended"]
    assert "2.0 KiB" in lines[1] and "12 B" in lines[1] and lines[1].endswith("uptime - ended closed")
    if colour:
        assert coloured("\n".join(said), "90", "ended")
    else:
        assert "\x1b" not in "".join(said)
