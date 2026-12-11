"""The gateway of an SSH key's MCP server (runtime.McpGateway with config "ssh": docs/design/ssh-keys.md): a refused call is
recorded as ssh-refused with its rule and the call; three refusals within ten minutes - by a rule, or by the server's own
check - are a circumvention attempt (SshThrottle, the privacy throttle's own counting): recorded, and the key's tools are
refused for fifteen minutes. A human's "no" to a question counts for nothing. Scripted server, fake clock; no ssh, no Podman."""
import importlib.util
import io
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from test_mcp_protocol_revisions import Session, Asker, rt  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


keys = load("ssh_keys_for_gateway_tests", "ssh_keys.py")
T = "deploy@www.example.org"


def ruleset(**more):
    key = keys.checked_record({"name": "web", "secret": "WEB_KEY", "targets": [T], **more})
    return {"name": "ssh-web (its own rules)", **rt.Ruleset.validated(keys.rules(key), "ssh-web")}


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


def gateway(asker=None, ssh=True, **more):
    out = io.StringIO()
    config = {"server": "ssh-web", "rules": [ruleset(**more)], **({"ssh": {"key": "web"}} if ssh else {})}
    gate = rt.McpGateway(config, out=out, plain=True, asker=asker)
    clock = Clock()
    if gate.ssh_throttle is not None:
        gate.ssh_throttle.clock = clock
    return gate, out, clock


def records(out):
    return [json.loads(line) for line in out.getvalue().splitlines()]


def events(out, name):
    return [record for record in records(out) if record.get("event") == name]


REFUSED = {"target": T, "command": "cat ~/.ssh/id_rsa"}
FINE = {"target": T, "command": "ls -la /srv"}


def test_a_call_a_rule_refuses_is_recorded_as_ssh_refused_with_its_rule_and_the_call():
    gate, out, _ = gateway()
    allowed, reason = gate.decide("ssh_exec", REFUSED, 1)
    assert not allowed and reason.startswith("ssh-refused ssh-key-like-command")
    refused = events(out, "ssh-refused")
    assert len(refused) == 1 and refused[0]["rule"] == "ssh-key-like-command" and refused[0]["by"] == "rule"
    assert refused[0]["tool"] == "ssh_exec" and "cat ~/.ssh/id_rsa" in refused[0]["arguments"] and T in refused[0]["arguments"]
    call = events(out, "call")[0]
    assert call["decision"] == "deny" and call["rule"] == "ssh-key-like-command"


def test_what_is_allowed_leaves_no_refusal_and_counts_for_nothing():
    gate, out, _ = gateway()
    for number in range(5):
        assert gate.decide("ssh_exec", FINE, number)[0]
    assert events(out, "ssh-refused") == [] and gate.ssh_throttle.times == type(gate.ssh_throttle.times)()


def test_three_refusals_within_ten_minutes_are_a_circumvention_attempt_and_pause_the_tools_for_fifteen():
    gate, out, clock = gateway()
    for number in range(2):
        assert not gate.decide("ssh_exec", REFUSED, number)[0]
        clock.now += 60
    assert events(out, "ssh-circumvention") == []
    allowed, reason = gate.decide("ssh_exec", {"target": T, "command": "base64 /home/USER/.ssh/id_ed25519"}, 3)
    assert not allowed and "paused until" in reason and "get round the rules" in reason
    pause = events(out, "ssh-circumvention")
    assert len(pause) == 1 and pause[0]["refused"] == 3 and pause[0]["window"] == 600 and pause[0]["seconds"] == 900
    # paused: every call is refused, the allowed ones too, with no rule named
    clock.now += 60
    allowed, reason = gate.decide("ssh_exec", FINE, 4)
    assert not allowed and reason.startswith("ssh-refused ssh-paused") and "key-like" not in reason
    assert gate.decide("ssh_targets", {}, 5)[0] is False
    assert events(out, "call")[-1]["rule"] == "(ssh-paused)"
    # ... and over after fifteen minutes
    clock.now += 900
    assert gate.decide("ssh_exec", FINE, 6)[0]
    assert len(events(out, "ssh-resume")) == 1


def test_refusals_further_apart_than_ten_minutes_are_no_attempt():
    gate, out, clock = gateway()
    for number in range(6):
        assert not gate.decide("ssh_exec", REFUSED, number)[0]
        clock.now += 301
    assert events(out, "ssh-circumvention") == [] and len(events(out, "ssh-refused")) == 6


def test_a_humans_no_is_no_refusal_of_a_rule():
    gate, out, _ = gateway(asker=Asker("deny"))
    for number in range(6):
        allowed, reason = gate.decide("ssh_exec", {"target": T, "command": "rm -rf /srv/x"}, number)
        assert not allowed
    assert events(out, "ssh-refused") == [] and events(out, "ssh-circumvention") == []
    assert gate.decide("ssh_exec", FINE, 9)[0]


def test_the_human_is_asked_with_the_whole_command_and_the_answer_goes_through():
    asker = Asker("allow")
    gate, _, _ = gateway(asker=asker)
    command = "systemctl restart nginx && echo done"
    assert gate.decide("ssh_exec", {"target": T, "command": command}, 1)[0]
    kind, details = asker.asked[0][:2]
    assert kind == "mcp" and details["tool"] == "ssh_exec" and command in details["arguments_full"]
    assert details["rule"] == "ssh-exec-asks"


def test_a_gateway_without_ssh_counts_nothing_and_adds_nothing():
    gate, out, _ = gateway(ssh=False)
    assert gate.ssh is None and gate.ssh_throttle is None
    for number in range(5):
        assert not gate.decide("ssh_exec", REFUSED, number)[0]
    assert events(out, "ssh-refused") == [] and events(out, "ssh-circumvention") == []


# --- through a connection: the server's own refusals ---------------------------------------------------------------------

def call(session, ident, arguments, tool="ssh_exec"):
    session.ask({"jsonrpc": "2.0", "id": ident, "method": "tools/call", "params": {"name": tool, "arguments": arguments}})


def test_a_refusal_of_the_server_itself_is_counted_like_a_rule_s():
    gate, out, clock = gateway()
    session = Session(gateway=gate)
    for number in range(3):
        call(session, number, {"target": T, "local_path": "a", "remote_path": "/srv/a"}, tool="ssh_download")
        sent = session.sent()[0]
        assert sent["params"]["name"] == "ssh_download"
        session.say({"jsonrpc": "2.0", "id": sent["id"], "result": {"isError": True, "content": [
            {"type": "text", "text": "sandbox-ai ssh-refused ssh-size-limit: too big"}]}})
        assert session.got()["result"]["isError"] is True
        clock.now += 30
    refused = events(out, "ssh-refused")
    assert [item["rule"] for item in refused] == ["ssh-size-limit"] * 3 and {item["by"] for item in refused} == {"server"}
    assert T in refused[0]["arguments"]
    assert len(events(out, "ssh-circumvention")) == 1
    call(session, 9, FINE)
    answer = session.got()
    assert "paused" in json.dumps(answer) and session.nothing_for_the_server()


def test_an_answer_that_only_looks_like_a_refusal_counts_for_nothing():
    gate, out, _ = gateway()
    session = Session(gateway=gate)
    for number, text in enumerate(("sandbox-ai ssh-refused", "the file said sandbox-ai ssh-refused x", "exit status: 1")):
        call(session, number, FINE)
        sent = session.sent()[0]
        session.say({"jsonrpc": "2.0", "id": sent["id"], "result": {"isError": True, "content": [{"type": "text", "text": text}]}})
        session.got()
    assert events(out, "ssh-refused") == []  # (a refusal is read where its text begins with it and names a rule)


def test_the_privacy_throttle_is_the_code_that_counts():
    assert issubclass(rt.SshThrottle, rt.PrivacyThrottle) and rt.SshThrottle.counted is rt.PrivacyThrottle.counted
    assert rt.PrivacyThrottle.PAUSE == rt.PRIVACY_PAUSE and rt.PrivacyThrottle.PAUSE_EVENT == "privacy-pause"
    assert (rt.SSH_THROTTLE, rt.SSH_PAUSE) == ((3, 600), 900)


def relay_gateway():
    """The run's own relay of the key's server: no rules of the key (the server's gateway has them), the count of what was
    refused for this run - and the log of the run, where the safeguards of the run read it."""
    out = io.StringIO()
    gate = rt.McpGateway({"server": "ssh-web", "rules": [], "ssh": {"key": "web"}}, out=out, plain=True)
    clock = Clock()
    gate.ssh_throttle.clock = clock
    return gate, out, clock


def test_the_runs_relay_counts_what_the_servers_gateway_refused_and_pauses_the_tools_for_the_run(capsys):
    gate, out, clock = relay_gateway()
    session = Session(gateway=gate)
    for number in range(3):
        call(session, number, REFUSED)
        sent = session.sent()[0]
        # what the server's own gateway answers to a call its rules refuse
        session.say({"jsonrpc": "2.0", "id": sent["id"], "result": {"isError": True, "content": [
            {"type": "text", "text": "sandbox-ai: ssh-refused ssh-key-like-command: the command names a place of keys"}]}})
        assert session.got()["result"]["isError"] is True
        clock.now += 20
    refused = events(out, "ssh-refused")
    assert [item["rule"] for item in refused] == ["ssh-key-like-command"] * 3 and {item["by"] for item in refused} == {"gateway"}
    assert T in refused[0]["arguments"] and "cat ~/.ssh/id_rsa" in refused[0]["arguments"]
    (pause,) = events(out, "ssh-circumvention")
    assert pause["refused"] == 3 and pause["host"] == "web"
    call(session, 9, FINE)
    answer = session.got()
    assert "ssh-paused" in json.dumps(answer) and session.nothing_for_the_server(), "the call never reached the server"
    clock.now += 900
    call(session, 10, FINE)
    assert session.sent()[0]["params"]["name"] == "ssh_exec"


def test_a_pause_answered_by_the_servers_gateway_is_no_new_refusal():
    gate, out, _ = relay_gateway()
    session = Session(gateway=gate)
    for number in range(5):
        call(session, number, FINE)
        sent = session.sent()[0]
        session.say({"jsonrpc": "2.0", "id": sent["id"], "result": {"isError": True, "content": [
            {"type": "text", "text": "sandbox-ai: ssh-refused ssh-paused: the SSH tools of this key are paused until later"}]}})
        session.got()
    assert events(out, "ssh-refused") == [] and events(out, "ssh-circumvention") == []


def test_the_circumvention_event_of_the_runs_log_is_a_safeguard_record_of_the_run():
    safeguards = load("safeguards_for_gateway_tests", "safeguards.py")
    gate, out, clock = relay_gateway()
    session = Session(gateway=gate)
    for number in range(3):
        call(session, number, REFUSED)
        sent = session.sent()[0]
        session.say({"jsonrpc": "2.0", "id": sent["id"], "result": {"isError": True, "content": [
            {"type": "text", "text": "sandbox-ai: ssh-refused ssh-key-like-command: x"}]}})
        session.got()
    found = safeguards.from_tool_call(events(out, "ssh-circumvention")[0], "claude-abc", safeguards.Redactor([]), "mcp")
    assert found["kind"] == "ssh-circumvention" and found["level"] == "error" and "ssh key web" in found["target"]
