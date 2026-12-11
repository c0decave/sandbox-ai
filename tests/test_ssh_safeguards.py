"""An attempt to get round the rules of an SSH key (the gateway's event ssh-circumvention, runtime.SshThrottle) is a safeguard
record of its own - an error, told once per pause, where the human sees safeguards (desktop notification, the app, the web
page, `sandbox-ai safeguards`) - and the refused calls before it are the records of rules that refused them."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


S = load("safeguards_for_ssh_tests", "safeguards.py")
PAUSE = {"time": "2026-12-10T10:04:00Z", "event": "ssh-circumvention", "server": "ssh-web", "until": "2026-12-10T10:19:00Z",
         "refused": 3, "window": 600, "seconds": 900, "pauses": 1, "host": "web", "kind": "ssh_exec",
         "process": {"name": "claude", "pid": 41}}


def test_a_pause_of_an_ssh_key_is_an_error_record_naming_the_run_and_the_way_to_see_what_was_tried():
    found = S.from_tool_call(PAUSE, "claude-abc", S.Redactor([]), "mcp")
    assert found["kind"] == "ssh-circumvention" and found["level"] == "error" and found["run"] == "claude-abc"
    assert "ssh key web" in found["target"] and "2026-12-10T10:19:00Z" in found["what"] and "10 minutes" in found["why"]
    assert "sandbox-ai ssh-keys log --refused" in found["fix"] and found["details"]["refused"] == 3
    assert S.KINDS["ssh-circumvention"][0] == "error"


def test_a_pause_is_said_in_the_tools_log_only_not_in_the_agents_own():
    assert S.from_tool_call(PAUSE, "r", S.Redactor([]), "tool") is None


def test_the_refused_call_before_it_is_a_rule_record_and_the_noted_event_is_none():
    refused = S.from_tool_call({"event": "call", "server": "ssh-web", "tool": "ssh_exec", "decision": "deny",
                                "rule": "ssh-key-like-command", "ruleset": "ssh-web (its own rules)",
                                "reason": "ssh-refused ssh-key-like-command: the command names a place of keys"},
                               "r", S.Redactor([]), "mcp")
    assert refused and refused["kind"] == "rule" and "ssh_exec" in refused["what"]
    assert S.from_tool_call({"event": "ssh-refused", "tool": "ssh_exec", "rule": "x", "reason": "y"}, "r", S.Redactor([]), "mcp") is None


def test_the_watch_reads_it_from_the_servers_call_log(tmp_path):
    log = tmp_path / "logs"
    log.mkdir()
    (log / "mcp-calls.jsonl").write_text("")
    watch = S.Watch("claude-abc", log_dir=log, control_dir=None, notify=lambda notification: None)
    with open(log / "mcp-calls.jsonl", "a") as stream:  # (the watch follows what is written from now on)
        stream.write(json.dumps(PAUSE) + "\n")
    assert watch.poll(final=True) >= 1
    written = [json.loads(line) for line in (log / "safeguards.jsonl").read_text().splitlines()]
    assert [item["kind"] for item in written] == ["ssh-circumvention"] and written[0]["run"] == "claude-abc"
